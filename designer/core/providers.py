"""OpenAI-compatible transports. Credentials never enter the document model."""
from hashlib import sha256
import os
import json
from PySide6.QtCore import QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

PROVIDERS = {
    "Local": ("http://127.0.0.1:11434/v1/chat/completions", ""),
    "OpenAI-compatible": ("https://localhost/v1/chat/completions", ""),
    "Cloud": ("https://api.openai.com/v1/chat/completions", ""),
}
ENVIRONMENT = {"Cloud": "OPENAI_API_KEY", "Local": "OLLAMA_API_KEY", "OpenAI-compatible": "XAML_DESIGNER_API_KEY"}


def secure_backend():
    try:
        import keyring
        backend = keyring.get_keyring()
        if type(backend).__module__ in {"keyring.backends.SecretService", "keyring.backends.Windows", "keyring.backends.macOS"}:
            return backend
    except Exception:
        pass
    return None


def credentials(action, profile, endpoint, token=""):
    if action == "Environment":
        value = os.getenv(ENVIRONMENT[profile])
        if not value:
            raise ValueError("Environment variable is unset: "+ENVIRONMENT[profile])
        return value
    store = secure_backend()
    if store is None:
        raise ValueError("No supported secure keyring. Use a session key or environment variable.")
    account = sha256((profile+"\n"+endpoint).encode()).hexdigest()
    try:
        if action == "Save key" and token:
            store.set_password("XamlDesigner", account, token)
            return token
        if action == "Load key":
            return store.get_password("XamlDesigner", account) or ""
        if action == "Remove key":
            store.delete_password("XamlDesigner", account)
            return ""
    except Exception:
        raise ValueError("Secure credential action failed.") from None
    raise ValueError("Enter a session key first.")


class ProviderManager(QNetworkAccessManager):
    @staticmethod
    def endpoint(profile, address):
        url = QUrl(address.strip())
        local = profile == "Local"
        if (not url.isValid() or not url.host() or url.userInfo() or url.hasQuery() or url.hasFragment()
                or (local and url.host() not in ("localhost", "127.0.0.1", "::1"))
                or url.scheme() not in (("http", "https") if local else ("https",))):
            raise ValueError("Use loopback for local models or HTTPS for cloud models. Enter credentials separately.")
        return url

    def submit(self, url, token, data=None):
        if data is None:
            url.setPath(url.path().removesuffix("/chat/completions").rstrip("/")+"/models")
        request = QNetworkRequest(url)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        request.setTransferTimeout(60000)
        request.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")
        if token:
            request.setRawHeader(b"Authorization", b"Bearer " + token.encode())
        return self.get(request) if data is None else self.post(request, json.dumps(data).encode())
