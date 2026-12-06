E = {
"Nécessite un accès Internet depuis le serveur (registry.ollama.ai). Hugging Face : hf.co/<utilisateur>/<dépôt>:<quantification> (dépôts GGUF), ex. hf.co/bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M. Les dépôts dont la quantification est découpée en plusieurs fichiers (GGUF « sharded ») sont pris en charge : la console télécharge les morceaux et importe le modèle automatiquement.":
  "Requires Internet access from the server (registry.ollama.ai). Hugging Face: hf.co/<user>/<repo>:<quantization> (GGUF repos), e.g. hf.co/bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M. Repositories whose quantization is split into several files (sharded GGUF) are supported: the console downloads the parts and imports the model automatically.",
"Déploiement d'un modèle GGUF découpé": "Deploying a split GGUF model",
"Entièrement sur GPU": "Fully on GPU",
"GPU + mémoire système (ralenti)": "GPU + system memory (slower)",
"Trop gros pour ce serveur": "Too large for this server",
}
P = [
(r"^Modèle découpé en (\d+) morceau\(x\) — (.+) : téléchargement puis import\.\.\.$", "Model split into {1} part(s) — {2}: downloading then importing..."),
(r"^Modèle découpé en (\d+) morceau\(x\) : téléchargement puis import\.\.\.$", "Model split into {1} part(s): downloading then importing..."),
(r"^Modèle « (.+) » déployé\.$", "Model “{1}” deployed."),
(r"^Sur processeur \((.+)\)$", "On CPU ({1})"),
]
