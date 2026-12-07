from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
import os
import shutil
from .errors import require
from .files import read_json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECT = {
    "source": None, "target": None, "styles_config": "Source/config.json",
    "output_dir": "Outputs", "reports_dir": "Reports",
    "cli": "designcraft-cli", "port": 7979, "auto_connect": False,
    "timeout": 120, "render": True
}


def relative_path(value, root=ROOT):
    p = Path(value).expanduser()
    return p.resolve() if p.is_absolute() else (root / p).resolve()


def discover(extension, root=ROOT):
    return sorted(p.resolve() for p in (root / "Inputs").rglob("*" + extension) if p.is_file())


def resolve_input(value, extension, label, root=ROOT):
    if value:
        p = relative_path(value, root)
        require(p.is_file(), f"{label} introuvable: {p}")
        require(p.suffix.lower() == extension, f"{label}: extension {extension} attendue")
        return p
    candidates = discover(extension, root)
    require(len(candidates) == 1,
            f"{label}: {len(candidates)} fichier(s) {extension} dans Inputs. "
            "Lancer configurer ou fournir un chemin explicite.")
    return candidates[0]


@dataclass(frozen=True)
class Settings:
    root: Path
    source: Path
    target: Path | None
    styles_path: Path
    styles: dict
    output_dir: Path
    reports_dir: Path
    cli: str
    port: int
    auto_connect: bool
    timeout: float
    render: bool

    @classmethod
    def load(cls, args):
        root = relative_path(args.project_dir) if args.project_dir else ROOT
        project_path = root / "project.json"
        project = dict(DEFAULT_PROJECT)
        if project_path.exists():
            project.update(read_json(project_path))
        source = resolve_input(args.source or project["source"], ".md", "Markdown", root)
        target = None if args.command == "analyse" else resolve_input(args.target or project["target"], ".designcraft", "Modèle", root)
        styles_path = relative_path(args.config or project["styles_config"], root)
        if not styles_path.exists() and not args.config and not project_path.exists():
            styles_path = root / "Source/config.example.json"
        require(styles_path.is_file(), f"Configuration de styles introuvable: {styles_path}")
        styles = read_json(styles_path)
        require(isinstance(styles, dict), "Configuration de styles: objet JSON attendu")
        for key in ("heading_styles", "body_style", "character_styles", "parent", "geometry"):
            require(key in styles, f"Clé manquante dans les styles: {key}")
        styles.setdefault("max_pages", 500)
        styles.setdefault("table_max_height", 640)
        styles.setdefault("quote_style", None)
        require(isinstance(styles["heading_styles"], dict) and isinstance(styles["character_styles"], dict),
                "heading_styles et character_styles doivent être des objets JSON")
        require(isinstance(styles["body_style"], str) and styles["body_style"] and isinstance(styles["parent"], str) and styles["parent"],
                "body_style et parent doivent contenir des noms de styles/gabarit")
        require(all(value is None or isinstance(value, str) for value in styles["heading_styles"].values()),
                "heading_styles: chaque valeur doit être un nom de style ou null")
        require(all(value is None or isinstance(value, str) for value in styles["character_styles"].values()),
                "character_styles: chaque valeur doit être un nom de style ou null")
        geometry = styles["geometry"]
        for name in ("page_width", "page_height", "left", "width", "top", "bottom", "first_bottom"):
            require(isinstance(geometry, dict) and isinstance(geometry.get(name), (int, float)), f"geometry.{name}: nombre attendu")
        require(0 < geometry["top"] < geometry["first_bottom"] <= geometry["bottom"] <= geometry["page_height"],
                "geometry: limites verticales incohérentes")
        require(geometry["width"] > 0 and geometry["left"] >= 0 and geometry["left"]+geometry["width"] <= geometry["page_width"]+.1,
                "geometry: limites horizontales incohérentes")
        require(isinstance(styles["max_pages"], int) and styles["max_pages"] > 0, "max_pages doit être un entier positif")
        require(isinstance(styles["table_max_height"], (int, float)) and 0 < styles["table_max_height"] < geometry["bottom"]-geometry["top"],
                "table_max_height doit tenir dans un cadre principal")
        return cls(root, source, target, styles_path, styles,
                   relative_path(project["output_dir"], root), relative_path(project["reports_dir"], root),
                   args.cli or project["cli"], args.port if args.port is not None else int(project["port"]),
                   args.auto_connect or bool(project["auto_connect"]), float(project["timeout"]),
                   bool(project["render"]) and not args.no_render)

    def server_command(self):
        executable = shutil.which(self.cli)
        require(executable, f"CLI introuvable: {self.cli}. Renseigner cli dans project.json.")
        return [executable, "mcp"] + ([] if self.auto_connect else ["--connect", str(self.port)])

    def destination(self, explicit=None, in_place=False):
        require(not (explicit and in_place), "--output et --in-place sont incompatibles")
        if in_place:
            return self.target
        self.output_dir.mkdir(parents=True, exist_ok=True)
        p = relative_path(explicit, self.root) if explicit else self.output_dir / (self.target.stem + datetime.now().strftime("-%Y%m%d-%H%M%S-%f") + ".designcraft")
        require(p.suffix.lower() == ".designcraft", "La sortie doit avoir l'extension .designcraft")
        require(os.path.normcase(str(p)) != os.path.normcase(str(self.target)), "Utiliser --in-place pour écraser la cible")
        require(not p.exists(), f"La sortie existe déjà: {p}")
        require(p.parent.is_dir(), f"Dossier de sortie inexistant: {p.parent}")
        return p
