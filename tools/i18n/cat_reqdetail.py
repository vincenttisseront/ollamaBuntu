E = {
"Voir la demande en entier": "View the full request",
"non enregistré": "not recorded",
"Détail de la requête": "Request details",
"Demande": "Request",
"Modèle demandé": "Requested model",
"Attente dans la file": "Wait in queue",
"Requête doublée": "Duplicated request",
"Serveurs réessayés": "Servers retried",
"Données sensibles détectées": "Sensitive data detected",
"Aucun extrait pour cette requête.": "No excerpt for this request.",
"Le contenu des demandes n'est pas enregistré. ": "Request content is not recorded. ",
"Activer l'extrait de la demande": "Enable the request excerpt",
"Point d'API": "API endpoint",
"Jetons (entrée / sortie)": "Tokens (in / out)",
"Masquer les données sensibles dans l'extrait": "Mask sensitive data in the excerpt",
"Enregistrer les demandes sans masquer les données sensibles ? Le contenu brut (clés, e-mails, numéros…) sera stocké en clair sur ce serveur. À réserver au débogage.":
  "Record requests without masking sensitive data? The raw content (keys, emails, numbers…) will be stored in clear text on this server. For debugging only.",
"Ne pas masquer": "Do not mask",
"oui": "yes",
}
P = []

P += [
(r"^(\d+) caractères$", "{1} characters"),
]

E["Enregistrer aussi un extrait de la réponse du modèle"] = "Also record an excerpt of the model's response"
E["Réponse du modèle"] = "Model response"
