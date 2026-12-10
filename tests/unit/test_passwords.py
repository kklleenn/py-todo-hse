from app.features.users.service import digest, hash_password, password_matches


def test_password_hash_uses_a_salt_and_checks_the_password():
    encoded = hash_password("sample-password")

    assert encoded.count(":") == 1
    assert password_matches("sample-password", encoded)
    assert not password_matches("another-password", encoded)


def test_token_digest_is_stable_and_does_not_store_the_plain_token():
    token = "opaque-refresh-token"
    hashed = digest(token)

    assert digest(token) == hashed
    assert token not in hashed
    assert len(hashed) == 64
