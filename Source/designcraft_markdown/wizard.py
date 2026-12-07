import shutil
from .errors import require
from .files import read_json, write_json
from .settings import ROOT, DEFAULT_PROJECT, discover, relative_path


def choose_file(label, extension, previous, root):
    candidates = discover(extension, root)
    if previous:
        existing = relative_path(previous, root)
        if existing.is_file() and existing not in candidates: candidates.insert(0, existing)
    print(f"\n{label}")
    for number, path in enumerate(candidates, 1): print(f"  {number}. {path}")
    default = "1" if len(candidates) == 1 else ""
    answer = input(f"Numéro ou chemin du fichier{f' [{default}]' if default else ''}: ").strip().strip('"') or default
    if answer.isdigit() and 1 <= int(answer) <= len(candidates): path = candidates[int(answer)-1]
    else:
        require(answer, "Aucun fichier choisi")
        path = relative_path(answer, root)
    require(path.is_file() and path.suffix.lower() == extension, f"Fichier {extension} invalide: {path}")
    try: return path.relative_to(root).as_posix()
    except ValueError: return str(path)


def configure(args):
    root = relative_path(args.project_dir) if args.project_dir else ROOT
    path = root / "project.json"
    project = dict(DEFAULT_PROJECT)
    if path.exists(): project.update(read_json(path))
    project["source"] = choose_file("Source Markdown", ".md", project["source"], root)
    project["target"] = choose_file("Modèle DesignCraft", ".designcraft", project["target"], root)
    config = relative_path(project["styles_config"], root)
    if not config.exists():
        example = root/"Source/config.example.json"
        require(example.is_file(), f"Configuration d'exemple absente: {example}")
        config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(example, config)
        print(f"{config} créé depuis l'exemple; renseigner les correspondances nécessaires.")
    cli = input(f"CLI [{project['cli']}]: ").strip().strip('"')
    if cli: project["cli"] = cli
    for folder in ("Inputs", project["output_dir"], project["reports_dir"]): relative_path(folder, root).mkdir(parents=True, exist_ok=True)
    write_json(path, project)
    print(f"Configuration du projet enregistrée: {path}\nLe fichier de styles existant n'a pas été modifié.")
