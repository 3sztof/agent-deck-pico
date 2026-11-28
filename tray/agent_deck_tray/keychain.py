"""The cmux socket password in the macOS Keychain (service agent-deck, account cmux-socket),
the same item the bridge reads (host/bridge.py keychain_password). Uses the Security framework
directly, so the password never appears on a command line or in a log.
"""

SERVICE, ACCOUNT = "agent-deck", "cmux-socket"


def _query():
    import Security

    return {Security.kSecClass: Security.kSecClassGenericPassword,
            Security.kSecAttrService: SERVICE, Security.kSecAttrAccount: ACCOUNT}


def get():
    """The stored password, or "" when there is none (or no Keychain: not macOS)."""
    try:
        import Security
    except ImportError:
        return ""
    q = dict(_query())
    q[Security.kSecReturnData] = True
    q[Security.kSecMatchLimit] = Security.kSecMatchLimitOne
    status, data = Security.SecItemCopyMatching(q, None)
    if status != 0 or data is None:
        return ""
    return bytes(data).decode("utf-8", "replace")


def set(password):
    """Store (or replace) the password. Raises OSError with the Security status on failure."""
    import Security
    from Foundation import NSData

    data = NSData.dataWithBytes_length_(password.encode(), len(password.encode()))
    status = Security.SecItemUpdate(_query(), {Security.kSecValueData: data})
    if status == Security.errSecItemNotFound:
        q = dict(_query())
        q[Security.kSecValueData] = data
        q[Security.kSecAttrLabel] = "agent-deck: cmux socket password"
        status, _ = Security.SecItemAdd(q, None)
    if status != 0:
        raise OSError("Keychain error {}".format(status))


def delete():
    try:
        import Security
    except ImportError:
        return False
    return Security.SecItemDelete(_query()) == 0
