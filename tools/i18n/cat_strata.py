# Strata : carte de test de faisabilité et messages du serveur.
E = {
"Strata (test de faisabilité)": "Strata (feasibility test)",
"Strata garde les experts d'un modèle MoE dans un cache en mémoire vidéo qui s'adapte à la conversation, et peut garder le cache de contexte en mémoire système. Avant de l'intégrer, ce test dit si la carte le fait tourner et à quelle vitesse. Chaque étape est une tâche dont le résultat reste dans la liste des tâches du système ; rien n'est installé ni lancé sans votre clic.": "Strata keeps the experts of an MoE model in a video-memory cache that adapts to the conversation, and can keep the context cache in system memory. Before integrating it, this test tells whether the card can run it and how fast. Each step is a task whose result stays in the system task list; nothing is installed or started without your click.",
"1. Vérifier la machine": "1. Check the machine",
"Carte graphique, bibliothèques ROCm, mémoire, disque et moteurs en cours. Ne modifie rien.": "Graphics card, ROCm libraries, memory, disk and running engines. Changes nothing.",
"Vérifier la machine": "Check the machine",
"2. Installer Strata": "2. Install Strata",
"Commande d'installation (copiée du README de github.com/Niko1221/Strata)": "Installation command (copied from the README of github.com/Niko1221/Strata)",
"Installer": "Install",
"Seule une commande « curl » ou « wget » vers un fichier du dépôt Niko1221/Strata sur GitHub est acceptée, éventuellement suivie de « | sh » ou « | bash ». Elle s'exécute en tant qu'administrateur du serveur, une fois, à votre demande.": "Only a \"curl\" or \"wget\" command to a file of the Niko1221/Strata repository on GitHub is accepted, optionally followed by \"| sh\" or \"| bash\". It runs as the server administrator, once, at your request.",
"3. Mesurer le débit": "3. Measure throughput",
"Moteur à mesurer": "Engine to measure",
"Mesurer": "Measure",
"Contexte d'environ 8 000 jetons, réponses sans réflexion. Le critère de passage est d'au moins 25 jetons par seconde au décodage ; mesurez d'abord le moteur llama.cpp actuel pour avoir la référence. Un moteur llama.cpp doit être démarré pour être mesuré.": "Context of about 8,000 tokens, answers without thinking. The pass criterion is at least 25 tokens per second when decoding; measure the current llama.cpp engine first to get the reference. A llama.cpp engine must be started to be measured.",
"Strata installé": "Strata installed",
"Strata non installé": "Strata not installed",
"Strata (127.0.0.1:8080)": "Strata (127.0.0.1:8080)",
"Commande enregistrée.": "Command saved.",
"Installer Strata avec cette commande ? Elle télécharge puis exécute le programme d'installation publié par le dépôt de Strata, en tant qu'administrateur du serveur.": "Install Strata with this command? It downloads then runs the installer published by the Strata repository, as the server administrator.",
"commande d'installation : seule une commande « curl » ou « wget » vers un fichier du dépôt Niko1221/Strata sur GitHub est acceptée (éventuellement suivie de « | sh » ou « | bash »)": "installation command: only a \"curl\" or \"wget\" command to a file of the Niko1221/Strata repository on GitHub is accepted (optionally followed by \"| sh\" or \"| bash\")",
"adresse de mesure : http://127.0.0.1:port (le moteur doit tourner sur ce serveur)": "measurement address: http://127.0.0.1:port (the engine must run on this server)",
"renseignez d'abord la commande d'installation de Strata": "enter the Strata installation command first",
}
P = [
(r"llama\.cpp : (.+)", "llama.cpp: {1}"),
]
