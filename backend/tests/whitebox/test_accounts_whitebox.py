"""White-box tests: password hashing, the password policy and the login rate limiter (services/accounts).

Each test targets a specific branch of the code (statement + branch coverage); the comment names the branch."""

from hmap.services.accounts import security as sec
from hmap.services.accounts.ratelimit import RateLimiter

# ------------------------------------------------------------------ security.py


def test_hash_then_verify_round_trip() -> None:
    stored = sec.hash_password("blue-otter-lantern")
    assert stored.startswith("scrypt$")
    assert sec.verify_password("blue-otter-lantern", stored)
    assert not sec.verify_password("wrong-password", stored)


def test_verify_rejects_an_unknown_scheme() -> None:
    # branch: scheme != "scrypt"
    assert not sec.verify_password("x", "bcrypt$1$2$3$c2FsdA$aGFzaA")


def test_verify_rejects_a_malformed_hash() -> None:
    # branch: except (ValueError, TypeError) -> wrong number of fields / bad integers
    assert not sec.verify_password("x", "scrypt$only$three")
    assert not sec.verify_password("x", "scrypt$NaN$8$1$c2FsdA$aGFzaA")


def test_needs_rehash() -> None:
    assert not sec.needs_rehash(sec.hash_password("blue-otter-lantern"))
    assert sec.needs_rehash("scrypt$1024$8$1$c2FsdA$aGFzaA")      # old cost parameters
    assert sec.needs_rehash("scrypt$abc$8$1$c2FsdA$aGFzaA")       # branch: except ValueError


def test_password_policy_every_branch() -> None:
    assert sec.password_problem("short") == "Use at least 10 characters."
    assert sec.password_problem("a" * 257 + "bcd") == "Use at most 256 characters."
    assert sec.password_problem("Abcdefghij!") == "Include at least one number."
    assert sec.password_problem("abcdefgh1!") == "Include at least one uppercase letter."
    assert sec.password_problem("ABCDEFGH1!") == "Include at least one lowercase letter."
    assert sec.password_problem("Abcdefgh12").startswith("Include at least one special character")
    assert sec.password_problem("Aa1!Aa1!Aa1!") == "Use a less repetitive password."
    assert "name or email" in sec.password_problem("Tirth-was-here-1", email="tirth@example.test")
    assert "name or email" in sec.password_problem("X-rudra-x-2026", name="Rudra")
    assert sec.password_problem("Password123!") == "This password is too common."
    assert sec.password_problem("Blue-otter-lantern-4821", email="me@example.test", name="Sam") is None
    # short email local part / short name are not checked (len < 4)
    assert sec.password_problem("Abc-lantern-99", email="abc@example.test", name="abc") is None


def test_password_rules_list_matches_the_checks() -> None:
    """The sign-up checklist (frontend) shows PASSWORD_RULES; each rule has its own refusal."""
    assert [rule for rule, _ in sec.PASSWORD_RULES] == ["length", "max_length", "number", "upper", "lower", "special"]
    assert sec._is_special("!") and sec._is_special("-") and not sec._is_special("a") and not sec._is_special(" ")
    assert sec.password_problem("Blue otter lantern 4821") is not None        # spaces are not special characters
    assert sec.password_problem("Éclair-du-matin-7") is None                    # non-ASCII letters count as letters


def test_normalize_email_and_tokens() -> None:
    assert sec.normalize_email("  Me@Example.TEST ") == "me@example.test"
    assert sec.EMAIL_RE.match("me@example.test")
    assert not sec.EMAIL_RE.match("not-an-email")
    assert sec.valid_email("me@example.test")
    assert not sec.valid_email("a" * 64 + "@" + "b" * 190 + ".test")   # over 254 characters
    token = sec.new_token()
    assert len(token) >= 40 and token != sec.new_token()
    assert sec.token_hash(token) == sec.token_hash(token) and len(sec.token_hash(token)) == 64


# ------------------------------------------------------------------ ratelimit.py


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_rate_limiter_window_and_retry_after() -> None:
    clock = Clock()
    rl = RateLimiter(limit=2, window_s=60, clock=clock)
    assert rl.retry_after("ip") == 0                 # branch: no hits yet
    assert rl.allow("ip") and rl.allow("ip")
    assert not rl.allow("ip")                        # third attempt in the window is refused
    assert rl.retry_after("ip") == 61
    clock.now += 61                                  # branch: old hits leave the window
    assert rl.allow("ip")
    rl.reset("ip")
    assert rl.retry_after("ip") == 0


def test_rate_limiter_forgets_idle_keys_when_large() -> None:
    # branch: more than 10 000 keys -> idle keys are dropped to bound memory
    clock = Clock()
    rl = RateLimiter(limit=1, window_s=10, clock=clock)
    for i in range(10_001):
        rl.allow(f"k{i}")
    clock.now += 11
    rl.allow("fresh")
    assert set(rl._hits) == {"fresh"}
