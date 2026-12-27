from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from klenodi.plugin_engine.hookspecs import hookimpl


# The bundled broker plugins share the same Sinacor parser.
parser_path = Path(__file__).resolve().parents[1] / "_shared" / "bovespa_note.py"
spec = spec_from_file_location(f"{__name__}_parser", parser_path)
if spec is None or spec.loader is None:
    raise ImportError("Could not load the bundled Bovespa note parser")
parser = module_from_spec(spec)
spec.loader.exec_module(parser)


ISSUER = r"inter (?:distribuidora de titulos\b|dtvm\b)|banco inter(?:\s+s\.?a\.?)?\s*$"


class Plugin:
    @hookimpl
    def source_input(self, ctx, input_path):
        return parser.parse_statement(Path(input_path), "inter-brokerage-notes", ISSUER)
