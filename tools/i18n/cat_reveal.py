Q = "“{1}”"   # « … » -> “…”
E = {
"Revoir": "Reveal",
"clé indisponible": "key unavailable",
"Voici la clé complète. Elle donne le même accès que lors de sa création : ne la partagez qu'avec des applications de confiance.":
  "Here is the full key. It grants the same access as when it was created: share it only with trusted applications.",
"Cette clé a été créée avant que la console ne les conserve : seule son empreinte existe, la clé complète est irrécupérable. Supprimez-la et créez-en une nouvelle pour pouvoir la revoir ensuite.":
  "This key was created before the console kept them: only its fingerprint exists, and the full key cannot be recovered. Delete it and create a new one so it can be reviewed afterwards.",
"Copiez-la maintenant. Vous pourrez aussi la revoir plus tard avec le bouton « Revoir » de sa ligne.":
  "Copy it now. You can also review it later with the “Reveal” button on its row.",
"Création d'une clé d'API": "API key creation",
"Modification d'une clé d'API": "API key change",
"Suppression d'une clé d'API": "API key deletion",
"Affichage d'une clé d'API": "API key viewing",
}
P = [
(r"^Clé « (.+) » non disponible$", "Key " + Q + " unavailable"),
(r"^Clé « (.+) »$", "Key " + Q),
]
