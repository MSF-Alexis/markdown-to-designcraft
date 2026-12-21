# Code source

& "C:\Program Files\DesignCraft\designcraft.exe" --control 7979

Le point d'entrée est `main.py`; la logique est dans le package `designcraft_markdown`.

Consulter le README à la racine pour la migration et l'utilisation.

Ton fichier `config.json` existant doit rester ici; `config.example.json` est seulement un modèle.

Ne pas exécuter directement les modules internes. Depuis la racine:

```powershell
python .\Source\main.py
```
