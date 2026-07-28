import os

from matplotlib import rc

from data_analysis import prompts, tools  # noqa: F401
from data_analysis.server import mcp


def main() -> None:
    rc(
        "font",
        family=os.environ.get("MCP_FONT_FAMILY", "Pretendard GOV"),
    )
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
