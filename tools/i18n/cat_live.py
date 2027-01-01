E = {
"En direct": "Live", "Moteur en direct": "Live engine", "actualisé toutes les 2 secondes": "refreshed every 2 seconds",
"en attente d'une place": "waiting for a slot", "chargement du modèle": "loading the model", "lecture de la demande": "reading the request",
"réflexion": "thinking", "rédaction de la réponse": "writing the answer", "Demande": "Request", "Jetons écrits": "Tokens written",
"dont réflexion": "of which thinking", "Terminées": "Finished", "Journal du moteur": "Engine log", "vide": "empty",
"Aucune demande en cours.": "No request in progress.",
"Redémarrez ce moteur pour activer la vue en direct (il tourne encore avec l'ancien programme).": "Restart this engine to enable the live view (it is still running the previous program).",
"Aucun moteur ne tourne et aucun modèle n'est chargé.": "No engine is running and no model is loaded.",
}
P = [(r"État : (.+) · contexte (.+) · (\d+) demandes depuis le lancement du service", "State: {1} · context {2} · {3} requests since the service started"),
(r"Modèles chargés : (.+)", "Loaded models: {1}"), (r"Place (\d+) : (.+) jetons produits", "Slot {1}: {2} tokens produced")]
