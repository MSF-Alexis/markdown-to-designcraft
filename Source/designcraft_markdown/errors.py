class ProjectError(RuntimeError):
    """Arrêt contrôlé: aucune répétition automatique d'une modification."""


def require(condition, message):
    if not condition:
        raise ProjectError(message)
