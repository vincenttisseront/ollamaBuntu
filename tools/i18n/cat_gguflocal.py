E = {
"GGUF local (pour le moteur llama.cpp)": "Local GGUF (for the llama.cpp engine)",
"Certaines architectures récentes font planter l'import d'Ollama (« ollama create »). Ici, le fichier GGUF est téléchargé directement depuis Hugging Face dans un magasin à part, et un moteur llama.cpp le sert par son chemin — sans jamais passer par Ollama. Les modèles découpés en plusieurs morceaux (sharded) sont gérés : llama-server les recolle. Aucune limite de format. Les réglages du moteur (couches d'experts en mémoire système, contexte) sont à régler à la main : l'ajustement automatique lit la forme du modèle dans Ollama, indisponible ici.":
  "Some recent architectures crash Ollama's import (“ollama create”). Here the GGUF file is downloaded straight from Hugging Face into a separate store, and a llama.cpp engine serves it by path — never going through Ollama. Models split into several parts (sharded) are handled: llama-server reassembles them. No format limit. The engine settings (expert layers in system memory, context) must be set by hand: the automatic sizing reads the model's shape from Ollama, which is unavailable here.",
"Dépôt Hugging Face": "Hugging Face repository",
"Voir les quantifications": "Show quantizations",
"Modèles GGUF locaux": "Local GGUF models",
"fichiers incomplets": "incomplete files",
"Aucun GGUF local.": "No local GGUF.",
"Démarrage du téléchargement...": "Starting download...",
"Le fichier est téléchargé tel quel pour le moteur llama.cpp (pas d'import Ollama). Les modèles découpés sont recollés automatiquement.":
  "The file is downloaded as-is for the llama.cpp engine (no Ollama import). Split models are reassembled automatically.",
}
P = [
(r"^(\d+) morceaux$", "{1} parts"),
(r"^servi par le moteur « (.+) »$", "served by engine “{1}”"),
(r"^Mémoire vidéo de ce serveur : (.+) — un modèle à experts peut dépasser cette taille en laissant des experts en mémoire système\.$",
 "This server's video memory: {1} — an expert model can exceed this by keeping experts in system memory."),
(r"^Télécharger « (.+) » dans le magasin GGUF local \?$", "Download “{1}” into the local GGUF store?"),
(r"^Télécharger « (.+) » dans le magasin GGUF local \? Ce fichier est trop gros pour la mémoire de ce serveur : il faudra laisser des experts en mémoire système\.$",
 "Download “{1}” into the local GGUF store? This file is too large for this server's memory: some experts will have to stay in system memory."),
(r"^Télécharger « (.+) » dans le magasin GGUF local \? Il ne tiendra pas entièrement en mémoire vidéo\.$",
 "Download “{1}” into the local GGUF store? It will not fit entirely in video memory."),
(r"^GGUF « (.+) » téléchargé\. Créez un moteur llama\.cpp qui le sert\.$", "GGUF “{1}” downloaded. Create a llama.cpp engine to serve it."),
(r"^Créer un moteur llama\.cpp pour le GGUF local « (.+) » \? Réglez ensuite les couches d'experts en mémoire système et le contexte selon votre carte\.$",
 "Create a llama.cpp engine for the local GGUF “{1}”? Then set the expert layers in system memory and the context to match your card."),
(r"^Supprimer le GGUF local « (.+) » \((.+)\) du magasin \? Les fichiers sont effacés du disque\.$",
 "Remove the local GGUF “{1}” ({2}) from the store? The files are deleted from disk."),
]
