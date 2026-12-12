E = {
"Garde-fou des agents": "Agent guard",
"Pénalité de présence": "Presence penalty",
"Pour les agents de codage et les assistants qui appellent des outils. Les deux protections sont désactivées par défaut. L'échantillonnage ne complète que les réglages que la requête ne précise pas : un client qui fixe sa température garde la main. L'anti-boucle repère le modèle qui refait en rond le même appel d'outil avec les mêmes arguments et ajoute une note au dernier résultat d'outil (jamais un message système au milieu de la conversation).":
  "For coding agents and assistants that call tools. Both protections are off by default. Sampling only fills in the settings the request leaves out: a client that sets its own temperature keeps control. The loop guard spots a model that keeps making the same tool call with the same arguments and adds a note to the last tool result (never a system message in the middle of the conversation).",
"Détecter les boucles d'appels d'outils": "Detect tool-call loops",
"Répétitions avant la note": "Repetitions before the note",
"Appels examinés (fenêtre)": "Calls examined (window)",
"Note ajoutée au résultat de l'outil ({n} : nombre de répétitions, {tool} : nom de l'outil)": "Note added to the tool result ({n}: number of repetitions, {tool}: tool name)",
"0 à 2": "0 to 2",
"0 à 1": "0 to 1",
"0 à 200": "0 to 200",
"-2 à 2": "-2 to 2",
"Appliquer un échantillonnage par défaut": "Apply default sampling",
"Ajouter le profil « agent »": "Add the “agent” profile",
"Valeurs recommandées pour le mode réflexion des modèles Qwen": "Values recommended for the thinking mode of Qwen models",
"La première règle dont le nom correspond au modèle s'applique ; ": "The first rule whose name matches the model applies; ",
" remplace n'importe quels caractères (": " stands for any characters (",
" pour tous). Laisser un champ vide : ce réglage n'est pas touché.": " for all). Leave a field empty: that setting is not touched.",
"Aucune règle : rien n'est complété.": "No rule: nothing is filled in.",
"Mémoire système : ": "System memory: ",
"Mémoire système réservée aux invites déjà calculées : elle sert aux conversations laissées en attente. Plus elle est grande, plus il reste de conversations longues à reprendre sans les relire, mais elle s'ajoute à la mémoire déjà occupée par les experts du modèle.":
  "System memory reserved for prompts already computed: it serves conversations left waiting. The larger it is, the more long conversations can be resumed without re-reading them, but it adds to the memory already taken by the model's experts.",
"Un petit modèle propose plusieurs jetons que le grand modèle vérifie d'un coup : la réponse est la même, souvent plus vite (surtout en code et en reformulation). Pour des agents de codage, qui relisent sans cesse les mêmes fichiers, le mode « motifs répétés » est souvent le plus rentable : il ne demande aucun second modèle.":
  "A small model proposes several tokens that the large model checks in one go: the answer is the same, often faster (especially for code and rephrasing). For coding agents, which keep re-reading the same files, the “repeated patterns” mode is often the most worthwhile: it needs no second model.",
"Agent LibreChat (facultatif)": "LibreChat agent (optional)",
"Si vous indiquez l'identifiant d'un agent créé dans LibreChat (Agents > l'agent > Partager, ou l'adresse de sa page), l'assistant utilise cet agent : ses consignes, son modèle et ses outils prennent le pas sur les champs ci-dessous. Les agents créés à la main restent aussi disponibles dans le sélecteur.":
  "If you enter the identifier of an agent created in LibreChat (Agents > the agent > Share, or the address of its page), the assistant uses that agent: its instructions, model and tools take precedence over the fields below. Agents created by hand also remain available in the selector.",
}
P = [
(r"Sur 24 h : (\d+) boucle\(s\) signalée\(s\) au modèle( \(.*\))?, (\d+) demande\(s\) complétée\(s\) par l'échantillonnage par défaut\.", "Last 24 h: {1} loop(s) flagged to the model{2}, {3} request(s) completed by the default sampling."),
]
