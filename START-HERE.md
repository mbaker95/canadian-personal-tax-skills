# Start here

**Help me with my Canadian personal taxes.**

### Codex

Open this repository as the tools project and point Codex at `skills/canadian-personal-taxes/SKILL.md`. For discovery in a project's Codex skills directory, run `python tools/install_skills.py --target /path/to/project/.agents/skills`. The installer keeps the seven skills together and installs their referenced guidance under the same private toolkit directory. Run the CLI from the environment in which you installed the package. Restart the agent session if it has already loaded its skill catalog.

### Other agents

Give the agent [the front-door instructions](skills/canadian-personal-taxes/SKILL.md) and access to this checkout. Follow the linked specialist instructions as needed. A computer-use agent can work with supported software through its own authorized UI tools. An agent limited to files can prepare a case folder and software entry sheet.

### Français

« Aide-moi à préparer mes déclarations de revenus canadiennes. » Commencez avec la [compétence d’accueil](skills/canadian-personal-taxes/SKILL.md). Confirmez les années et le lieu de résidence pertinent pour chacune. Au Québec, distinguez la déclaration fédérale et la déclaration provinciale. Demandez les sources et le rapport dans la langue de votre choix.

### Workspace

Choose a private directory outside every Git repository, ideally on a device with encrypted storage. Keep one taxpayer per case. Only a single preparation process should edit a case at a time. Individual output files are written atomically. Re-run the affected command after interruption. Do not publish the case folder, even to a private code repository.

Use `case init` with the confirmed years; additional calls can add years. See [case data](docs/case-format.md). For handoff, send the next authorized agent the path to the case and the front-door skill. Passwords and session keys belong in the account sign-in flow.
