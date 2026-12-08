from datetime import datetime
from .errors import require
from .files import fingerprint, write_json
from .markdown import parse_markdown
from .mcp import MCPClient
from .designcraft.state import ImportState
from .designcraft.preparation import prepare
from .designcraft.layout import LayoutService
from .designcraft.text import insert_text
from .designcraft.tables import TableService
from .designcraft.styles import apply_styles
from .designcraft.validation import verify
from .designcraft.rendering import render_pages



def run(settings, args):
    folder = settings.reports_dir / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True, exist_ok=False)
    report = {"status": "started", "mode": args.command, "source": str(settings.source),
              "target": str(settings.target) if settings.target else None, "styles": str(settings.styles_path)}
    phase = "lecture Markdown"
    try:
        text = settings.source.read_text(encoding="utf-8-sig")
        report["source_sha256"] = fingerprint(text)
        plan = parse_markdown(text, settings.styles)
        write_json(folder/"plan.json", plan)
        require(plan["blocks"], "Source vide")
        require(not plan["issues"], "Analyse bloquée avant connexion/modification:\n- " + "\n- ".join(plan["issues"]))
        print(f"Markdown: {len(plan['blocks'])} blocs, {len(plan['headings'])} titres.")
        if args.command == "analyse":
            report["status"] = "analysis_only"
            print("Aucune connexion MCP; aucune modification de DesignCraft.")
            return folder
        save = bool(args.output or args.in_place or getattr(args, "save_copy", False))
        destination = settings.destination(args.output, args.in_place) if args.command == "generer" and save else None
        if destination: report["destination"] = str(destination)
        phase = "préparation MCP"
        with MCPClient(settings.server_command(), folder, settings.timeout) as client:
            state = ImportState()
            prepare(client, settings, plan, state, folder, args.replace_body)
            if args.command == "verifier":
                report["status"] = "mcp_check_only"
                print("Vérifications MCP réussies; contenu du document inchangé.")
                return folder
            print("Génération dans le document actif; ne pas manipuler la fenêtre.")
            layout = LayoutService(client, settings.styles, state)
            tables = TableService(client, settings.styles, state)
            phase = "insertion"
            insert_text(client, plan, state, layout)
            for block in plan["blocks"]:
                if block["kind"] == "table": tables.insert(block)
            phase = "styles"
            apply_styles(client, settings.styles, plan, state)
            tables.check_fit()
            phase = "pagination"
            layout.paginate()
            layout.remove_unused_tail()
            phase = "contrôles finaux"
            report["checks"] = verify(client, settings, plan, state, folder)
            if settings.render:
                phase = "rendus PNG"
                render_pages(client, state, folder, tables)
            phase = "enregistrement"
            if destination and args.in_place:
                client.call("save_document", {"path": str(destination)})
                report["status"] = "saved_in_place_visual_review_required"
                print(f"Enregistré sur la cible: {destination}")
            elif destination:
                client.execute("file.saveACopy", {"path": str(destination)})
                report["status"] = "copy_saved_visual_review_required"
                print(f"Copie enregistrée: {destination}")
            else:
                report["status"] = "unsaved_visual_review_required"
                print("Résultat laissé dans le document actif, non enregistré (Ctrl+S pour enregistrer).")
            print(f"Pages de contenu: {len(state.frames)}. Contrôle visuel restant.")
        return folder
    except BaseException as error:
        report.update(status="stopped", phase=phase, error=str(error))
        raise
    finally:
        write_json(folder/"report.json", report)
        print(f"Rapport: {folder}")