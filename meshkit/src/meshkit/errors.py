"""The single failure every broken guarantee raises (MK-14)."""

from pathlib import Path


class GuaranteeBroken(Exception):
    """A run cannot honour a contract guarantee.

    Renders as ``<product>.<port> [<contract>] broke <guarantee>: <detail>``,
    leaving out whichever parts are absent.
    """

    def __init__(
        self,
        guarantee: str,
        detail: str = "",
        *,
        product: str | None = None,
        port: str | None = None,
        contract: Path | None = None,
    ) -> None:
        self.guarantee = guarantee
        self.detail = detail
        self.product = product
        self.port = port
        self.contract = contract
        super().__init__(self._render())

    def _render(self) -> str:
        subject = ".".join(part for part in (self.product, self.port) if part)
        parts = [subject] if subject else []
        if self.contract is not None:
            parts.append(f"[{self.contract}]")
        parts.append(f"broke {self.guarantee}")
        message = " ".join(parts)
        return f"{message}: {self.detail}" if self.detail else message
