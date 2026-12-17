# Assistant PowerPoint (carte Plugins) et description de l'outil de présentation.
E = {
"Outil : le modèle compose un fichier .pptx natif (python-pptx), reprend le style d'un .pptx joint et corrige une présentation déjà générée. Licence MIT, aucun service externe obligatoire.": "Tool: the model builds a native .pptx file (python-pptx), reuses the style of an attached .pptx and fixes a presentation it already generated. MIT license, no external service required.",
"Assistant PowerPoint": "PowerPoint assistant",
"Prépare Open WebUI pour créer et reprendre des présentations : un modèle « Assistant PowerPoint » partagé avec tous les utilisateurs (outil de présentation activé, consigne sur l'ordre des appels, appels d'outils natifs) et la structure de l'outil en compétence. Les réglages « reprise d'un modèle .pptx » et « correction d'une présentation » de l'outil sont activés à l'installation. Pour un fichier joint volumineux, prévoyez un contexte d'au moins 16384 jetons sur le modèle.": "Prepares Open WebUI to create and reuse presentations: a \"PowerPoint assistant\" model shared with all users (presentation tool enabled, instruction on the order of calls, native tool calls) and the tool's structure as a skill. The tool's \"reuse an .pptx template\" and \"fix a presentation\" settings are turned on at install. For a large attached file, allow a context of at least 16384 tokens on the model.",
"Modèle de base": "Base model",
"Créer ou mettre à jour l'assistant": "Create or update the assistant",
"Préparation d'Open WebUI...": "Preparing Open WebUI...",
"choisissez le modèle sur lequel bâtir l'assistant": "choose the model to build the assistant on",
"installez d'abord l'outil « Générer des présentations PowerPoint »": "install the \"Generate PowerPoint presentations\" tool first",
}
P = [
(r"Assistant PowerPoint créé sur (.+)\.", "PowerPoint assistant created on {1}."),
(r"Assistant PowerPoint mis à jour sur (.+)\.", "PowerPoint assistant updated on {1}."),
(r"structure de l'outil non récupérée \((.+)\) : l'assistant est créé sans la compétence « slides-schema »", "tool structure not retrieved ({1}): the assistant is created without the \"slides-schema\" skill"),
]
