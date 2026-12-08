import argparse
import sys
from .errors import ProjectError


def build_parser():
    parser = argparse.ArgumentParser(prog="dc-md", description="Markdown vers DesignCraft, sans IA.")
    parser.add_argument("--project-dir", help="Racine du projet; sinon déduite du dossier Source")
    parser.add_argument("--debug", action="store_true", help="Afficher la trace Python complète")
    sub = parser.add_subparsers(dest="command")
    for name, description in (("analyse", "Analyser le Markdown sans MCP"),
                              ("verifier", "Contrôler le document par MCP sans modifier son contenu"),
                              ("generer", "Importer et enregistrer dans Outputs")):
        command = sub.add_parser(name, help=description)
        command.add_argument("--source", help="Chemin Markdown, relatif à la racine ou absolu")
        command.add_argument("--target", help="Chemin du modèle DesignCraft")
        command.add_argument("--config", help="Fichier JSON des styles")
        command.add_argument("--cli", help="Chemin réel de designcraft-cli")
        command.add_argument("--port", type=int, help="Port du contrôle DesignCraft")
        command.add_argument("--auto-connect", action="store_true", help="Utiliser mcp sans --connect")
        command.add_argument("--replace-body", action="store_true", help="Autoriser le remplacement des pages après la couverture")
        command.add_argument("--no-render", action="store_true", help="Ne pas exporter de PNG")
        command.add_argument("--output", help="Destination explicite .designcraft (generer)")
        command.add_argument("--in-place", action="store_true", help="Écraser explicitement la cible (generer)")
        command.add_argument("--save-copy", action="store_true", help="Enregistrer une copie horodatée dans Outputs, sans quitter le document actif (generer)")
    sub.add_parser("configurer", help="Choisir les fichiers une fois et mémoriser les chemins")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        if not sys.stdin.isatty(): parser.print_help(); return 0
        print("\nMarkdown → DesignCraft\n1. Analyser le Markdown\n2. Vérifier la connexion et le modèle\n3. Générer dans Outputs\n4. Configurer les fichiers\n0. Quitter")
        choice = input("Choix: ").strip()
        if choice == "0": return 0
        command = {"1": "analyse", "2": "verifier", "3": "generer", "4": "configurer"}.get(choice)
        if command is None: print("Choix invalide.", file=sys.stderr); return 2
        prefix = (["--project-dir", args.project_dir] if args.project_dir else []) + (["--debug"] if args.debug else [])
        args = parser.parse_args(prefix+[command])
    try:
        if args.command == "configurer":
            from .wizard import configure
            configure(args)
        else:
            from .settings import Settings
            from .application import run
            run(Settings.load(args), args)
        return 0
    except ModuleNotFoundError as error:
        if args.debug: raise
        print(f"Dépendance manquante: {error.name}. Exécuter: python -m pip install -e .", file=sys.stderr)
        return 1
    except (ProjectError, OSError, ValueError, KeyError) as error:
        if args.debug: raise
        print(f"ARRÊT: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interruption. Si la génération avait commencé, vérifier l'état de DesignCraft avant de relancer.", file=sys.stderr)
        return 130
