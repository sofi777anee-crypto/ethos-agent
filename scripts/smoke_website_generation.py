from pathlib import Path
import tempfile

from hermes_cli.web_routers.website_task_orchestrator import run_task


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="hermes-website-smoke-") as raw:
        project = Path(raw)
        engine, result = run_task(
            project,
            "Create a tiny single-page English landing website for a coffee shop named Smoke Test Cafe. Use index.html and style.css only, with a hero heading and a menu section. Keep it lightweight and do not install dependencies.",
            lambda instruction, existing: {},
        )
        files = sorted(result.get("files", {}))
        print(f"engine={engine}")
        print(f"files={','.join(files)}")
        if "index.html" not in files:
            raise SystemExit("smoke test failed: index.html missing")
        if not result["files"]["index.html"].strip():
            raise SystemExit("smoke test failed: index.html empty")
        print("smoke_test=passed")


if __name__ == "__main__":
    main()
