"""Password, passphrase and seed phrase generation.

All randomness comes from the `secrets` module (the OS CSPRNG).
"""

from __future__ import annotations

import hashlib
import math
import secrets
import string
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

LOWER = string.ascii_lowercase
UPPER = string.ascii_uppercase
DIGITS = string.digits
SYMBOLS = "!#$%&()*+,-./:;<=>?@[]^_{|}~"
AMBIGUOUS = frozenset("Il1|O0o`'\"")

SEED_WORD_COUNTS = (12, 15, 18, 21, 24)

_rng = secrets.SystemRandom()


@dataclass(frozen=True)
class Generated:
    value: str
    entropy: float  # bits


@cache
def _wordlist(name: str) -> tuple[str, ...]:
    text = files("keyhold.wordlists").joinpath(name).read_text(encoding="utf-8")
    return tuple(w for w in (line.strip() for line in text.splitlines()) if w)


def eff_words() -> tuple[str, ...]:
    return _wordlist("eff_large.txt")


def bip39_words() -> tuple[str, ...]:
    words = _wordlist("bip39_english.txt")
    assert len(words) == 2048
    return words


# -- random character passwords ---------------------------------------------


def generate_password(
    length: int = 20,
    *,
    lower: bool = True,
    upper: bool = True,
    digits: bool = True,
    symbols: bool = True,
    exclude_ambiguous: bool = False,
) -> Generated:
    """Random password guaranteed to contain at least one of each enabled class."""
    classes = [
        chars for enabled, chars in ((lower, LOWER), (upper, UPPER), (digits, DIGITS), (symbols, SYMBOLS)) if enabled
    ]
    if exclude_ambiguous:
        classes = [("".join(c for c in chars if c not in AMBIGUOUS)) for chars in classes]
    if not classes:
        raise ValueError("Select at least one character set")
    if length < len(classes):
        raise ValueError(f"Length must be at least {len(classes)} for the selected sets")

    pool = "".join(classes)
    chars = [secrets.choice(c) for c in classes]
    chars += [secrets.choice(pool) for _ in range(length - len(chars))]
    _rng.shuffle(chars)
    return Generated("".join(chars), length * math.log2(len(pool)))


# -- word-based --------------------------------------------------------------


def generate_passphrase(
    words: int = 6,
    *,
    separator: str = "-",
    capitalize: bool = False,
    add_number: bool = False,
) -> Generated:
    """Diceware-style passphrase from the EFF large wordlist (12.9 bits/word)."""
    if words < 1:
        raise ValueError("Use at least one word")
    wordlist = eff_words()
    chosen = [secrets.choice(wordlist) for _ in range(words)]
    if capitalize:
        chosen = [w.capitalize() for w in chosen]
    entropy = words * math.log2(len(wordlist))
    if add_number:
        i = secrets.randbelow(words)
        chosen[i] += str(secrets.randbelow(10))
        entropy += math.log2(10 * words)
    return Generated(separator.join(chosen), entropy)


def entropy_to_mnemonic(entropy: bytes) -> str:
    """Encode entropy as a BIP39 mnemonic (with checksum)."""
    if len(entropy) not in (16, 20, 24, 28, 32):
        raise ValueError("BIP39 entropy must be 128-256 bits in 32-bit steps")
    ent_bits = len(entropy) * 8
    cs_bits = ent_bits // 32
    checksum = hashlib.sha256(entropy).digest()[0] >> (8 - cs_bits)
    bits = (int.from_bytes(entropy, "big") << cs_bits) | checksum
    total = ent_bits + cs_bits
    wordlist = bip39_words()
    return " ".join(wordlist[(bits >> (total - 11 * (i + 1))) & 0x7FF] for i in range(total // 11))


def is_valid_mnemonic(phrase: str) -> bool:
    """Check that a phrase is made of BIP39 words with a correct checksum."""
    words = phrase.split()
    if len(words) not in SEED_WORD_COUNTS:
        return False
    index = {w: i for i, w in enumerate(bip39_words())}
    try:
        bits = 0
        for w in words:
            bits = (bits << 11) | index[w]
    except KeyError:
        return False
    total = len(words) * 11
    cs_bits = total // 33
    entropy = (bits >> cs_bits).to_bytes((total - cs_bits) // 8, "big")
    return entropy_to_mnemonic(entropy) == " ".join(words)


def generate_seed_phrase(words: int = 24) -> Generated:
    """BIP39-compatible mnemonic (12-24 words)."""
    if words not in SEED_WORD_COUNTS:
        raise ValueError(f"Word count must be one of {SEED_WORD_COUNTS}")
    nbytes = words * 11 * 32 // 33 // 8
    return Generated(entropy_to_mnemonic(secrets.token_bytes(nbytes)), nbytes * 8)


# -- other formats -----------------------------------------------------------


def generate_pin(length: int = 6) -> Generated:
    if length < 1:
        raise ValueError("PIN length must be at least 1")
    return Generated("".join(secrets.choice(DIGITS) for _ in range(length)), length * math.log2(10))


def generate_hex(nbytes: int = 32) -> Generated:
    if nbytes < 1:
        raise ValueError("Key size must be at least 1 byte")
    return Generated(secrets.token_hex(nbytes), nbytes * 8)


# -- strength ----------------------------------------------------------------


# Pattern matching in the spirit of zxcvbn, kept small and dependency-free:
# a password is split into the cheapest sequence of tokens an attacker would
# guess (common passwords, dictionary words, years, keyboard runs, sequences,
# repeats), with any other character costing a brute-force guess.

_KEYBOARD_ROWS = ("1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm", "!@#$%^&*()")
_KEYBOARD_RUNS = frozenset(
    run[i:j]
    for row in _KEYBOARD_ROWS
    for run in (row, row[::-1])
    for i in range(len(run))
    for j in range(i + 3, len(run) + 1)
)
_KEYBOARD_BITS = math.log2(sum(len(r) for r in _KEYBOARD_ROWS)) + 1  # start key + direction
_YEAR_BITS = math.log2(200)  # 1900-2099
# Common character substitutions, undone before dictionary lookups. "1" is
# tried as both "i" and "l".
_LEET = (str.maketrans("4@38!1|0$5+7", "aaebiiiosstt"), str.maketrans("4@38!1|0$5+7", "aaebilloostt"))


def common_passwords() -> tuple[str, ...]:
    return _wordlist("common_passwords.txt")


@cache
def _dictionary() -> tuple[dict[str, float], int]:
    """Map each known word to its guessing cost in bits, and the longest word."""
    words = frozenset(eff_words()) | frozenset(bip39_words())
    word_bits = math.log2(len(words))
    costs = dict.fromkeys(words, word_bits)
    for rank, word in enumerate(common_passwords(), 1):
        costs[word] = min(costs.get(word, math.inf), math.log2(rank + 1))
    return costs, max(map(len, costs))


def _class_bits(c: str) -> float:
    if c.isdigit():
        return math.log2(10)
    if c.isalpha():
        return math.log2(26)
    return math.log2(33)


def _case_bits(token: str) -> float:
    upper = sum(c.isupper() for c in token)
    if upper == 0:
        return 0.0
    lower = sum(c.islower() for c in token)
    if lower == 0 or (upper == 1 and token[0].isupper()):
        return 1.0
    return math.log2(sum(math.comb(upper + lower, k) for k in range(1, min(upper, lower) + 1)))


def estimate_entropy(password: str) -> float:
    """Estimate the strength of a human-chosen password, in bits.

    Finds the cheapest way to build the password from common passwords,
    dictionary words, years, keyboard runs, sequences and repeats, charging
    a brute-force guess for every other character. Like any estimator it can
    only catch the patterns it knows; it errs on the side of a lower score.
    """
    if not password:
        return 0.0
    pool = 0
    if any(c in LOWER for c in password):
        pool += 26
    if any(c in UPPER for c in password):
        pool += 26
    if any(c in DIGITS for c in password):
        pool += 10
    if any(c in string.punctuation or c == " " for c in password):
        pool += 33
    if any(ord(c) > 127 for c in password):
        pool += 100
    char_bits = math.log2(max(pool, 2))

    words, longest = _dictionary()
    n = len(password)
    lower = password.lower()
    # Each spelling, with a prefix count of substituted characters (~1 bit each).
    spellings = []
    for text in (lower, *(lower.translate(t) for t in _LEET)):
        subs = [0]
        for a, b in zip(lower, text, strict=True):
            subs.append(subs[-1] + (a != b))
        if text == lower or subs[-1]:
            spellings.append((text, subs))
    # Ends of repeat runs ("aaaa") and sequences ("abcd", "4321") from each position.
    repeat_end, seq_end = [n] * n, [n] * n
    for i in range(n - 2, -1, -1):
        repeat_end[i] = repeat_end[i + 1] if lower[i] == lower[i + 1] else i + 1
        step = ord(lower[i + 1]) - ord(lower[i])
        if step not in (1, -1) or not (lower[i] + lower[i + 1]).isalnum():
            seq_end[i] = i + 1
        elif i + 2 < n and ord(lower[i + 2]) - ord(lower[i + 1]) == step:
            seq_end[i] = seq_end[i + 1]
        else:
            seq_end[i] = i + 2

    best = [0.0] + [math.inf] * n  # best[i]: cheapest cost of password[:i]
    for i in range(n):
        here = best[i]
        best[i + 1] = min(best[i + 1], here + char_bits)
        for j in range(i + 3, min(n, i + longest) + 1):
            for text, subs in spellings:
                cost = words.get(text[i:j])
                if cost is not None:
                    bits = here + cost + subs[j] - subs[i] + _case_bits(password[i:j])
                    best[j] = min(best[j], bits)
            if j - i <= 10 and lower[i:j] in _KEYBOARD_RUNS:
                best[j] = min(best[j], here + _KEYBOARD_BITS + math.log2(j - i))
        if i + 4 <= n and password[i : i + 4].isdigit() and password[i : i + 2] in ("19", "20"):
            best[i + 4] = min(best[i + 4], here + _YEAR_BITS)
        for end, extra in ((repeat_end[i], 0), (seq_end[i], 1)):
            if end - i >= 3:
                bits = here + _class_bits(lower[i]) + extra
                for j in range(i + 3, end + 1):  # any prefix of the run is a valid token too
                    best[j] = min(best[j], bits + math.log2(j - i))
    return best[n]


def strength_label(bits: float) -> str:
    if bits < 40:
        return "Weak"
    if bits < 64:
        return "Fair"
    if bits < 100:
        return "Strong"
    return "Very strong"
