# Aetherkor Prompt Studio

A Windows desktop app for preparing a musical style, lyrics, and a title, then copying them into Suno.

**Français.** L'interface est en français. L'application prépare un style, des paroles et un titre pour Suno. Elle a été développée avec Grok Build et prend en charge les modèles Grok de xAI. Projet indépendant, sans lien avec Suno.

Independent project, not affiliated with Suno.

## What it does

You describe a song: a theme, a style, instruments, voices, and a structure. The app asks an AI provider to draft the Suno style prompt, the lyrics, and a title. You can edit the result, save the song, and copy each part into Suno.

The interface is in French.

Aetherkor Prompt Studio was developed with Grok Build. It supports Grok models from xAI, together with the other providers listed below.

## Features

- **Assistant.** Before writing, it asks questions. You answer them, ask for more, or tell it to write now. It can propose the song settings, and later suggest a change to the lyrics, the style, or the title.
- **Voices and characters.** You add several voices, optionally give each a character name, and choose how they sing. Group voices are included. In the structure, lines can be assigned to them.
- **Structure editor.** You build the song section by section, set their order, and note the rhyme, the mood, and who sings.
- **Lyric languages.** You choose the language of the lyrics, or type one that is not in the list. When the lyrics are not in French, a French translation is shown. An instrumental piece has no lyrics and no singing.
- **Costs.** Before a generation, the app shows an estimate. It then records the real cost. The Coûts tab totals today, this week, and this month, and can export a CSV file.
- **Library.** Songs are saved on your computer. You can open one again, mark favorites, duplicate or rename a song, export it as text or Markdown, and import an older folder of songs.

## Screenshots

![Main window](docs/screenshots/main-window.png)

The main window: the French composer, with the theme and the options.

![Style, lyrics, and title](docs/screenshots/style-and-lyrics.png)

A finished style prompt, lyrics, and title, ready to copy into Suno.

![Library](docs/screenshots/library.png)

The library of saved songs.

## Install

Windows, with Python 3.11 or newer.

```
python -m pip install -r requirements.txt
```

Double-click `Lancer.bat`.

To build a standalone program (Python is then not required to run it), double-click `build.bat`. The program is created at:

`dist\AetherkorPromptStudio\AetherkorPromptStudio.exe`

## Use

1. Open the **Compositeur** tab.
2. Describe the song (theme, style, voices, structure), or use the assistant.
3. Choose an AI provider and generate.
4. Copy the style, the lyrics, and the title into Suno.
5. Save the song. It appears in the **Bibliothèque** tab.

API keys stay on your computer: in the Windows credential vault, or in a `.env` file next to `Lancer.bat`. Copy `.env.example` to `.env` and fill in one key. Do not share that file.

Songs are stored in `%APPDATA%\AetherkorPromptStudio`.

If songs are still in `%APPDATA%\SunoPromptGenerator`, the first launch copies that folder and leaves the old one in place.

## AI providers

- DeepSeek
- OpenAI
- Groq
- OpenRouter
- xAI (Grok models)

## Tests

From the project folder:

```
python -m pytest -q
```

Tests use fake providers. They do not spend API credits.

## License

MIT. See [LICENSE](LICENSE).
