# LibreChat devant OllamaBuntu

Ce guide branche [LibreChat](https://www.librechat.ai) sur le routeur d'OllamaBuntu (API compatible OpenAI) et, si vous avez un bastion
avec Keycloak, l'ouvre en SSO. **Rien ici n'a été testé sur une installation réelle** : les noms de variables viennent de la documentation de
LibreChat et sont à confirmer pour votre version.

## 1. Brancher LibreChat sur le routeur

1. Console > Système > Publication de l'API : créez une clé d'API **dédiée à LibreChat** (équipe, plafonds et modèles autorisés au choix).
2. Mettez la clé dans le `.env` de LibreChat : `OLLAMABUNTU_KEY=...`.
3. Dans `librechat.yaml` :

```yaml
endpoints:
  custom:
    - name: 'OllamaBuntu'
      apiKey: '${OLLAMABUNTU_KEY}'
      baseURL: 'https://<serveur>:<port publié>/v1'   # ou http://127.0.0.1:11434/v1 si LibreChat tourne sur le serveur lui-même
      models:
        default: ['qwen3:latest']
        fetch: true                                    # liste lue sur /v1/models, filtrée selon les modèles autorisés de la clé
      titleConvo: true
      titleModel: 'current_model'
      headers:
        X-Gateway-Metadata: '{"user_email":"{{LIBRECHAT_USER_EMAIL}}"}'   # voir « Identité » ci-dessous
```

## Identité : ce que voit le routeur

**Le routeur identifie un client par sa clé d'API, pas par un en-tête.** Les compteurs, les plafonds et le journal sont par clé et par équipe.
Le routeur **ne lit pas** `X-Gateway-Metadata` : l'en-tête ci-dessus n'a d'effet que si un proxy ou une passerelle placée entre LibreChat et le
routeur l'exploite. Il ne prouve rien non plus : c'est LibreChat qui l'affirme, la clé d'API reste la seule preuve. Pour suivre la consommation
par utilisateur, il faut une clé par utilisateur ou par équipe ; ce n'est pas fait aujourd'hui.

## 2. SSO derrière un bastion avec Keycloak (mode « OIDC délégué à l'application »)

LibreChat ne sait pas lire des en-têtes d'identité de confiance (`X-Remote-User`, `X-Forwarded-Email`) : il lui faut sa propre session OpenID Connect
sur le même fournisseur que le bastion. Le contrôle d'accès du bastion (`auth_request`) reste actif sur tout le sous-domaine ; l'utilisateur déjà
connecté n'est pas redemandé.

1. Keycloak, realm du portail : client confidentiel `librechat`, URI de redirection `https://librechat.<domaine>/oauth/openid/callback`.
2. Bastion : accès `subdomain_proxy`, authentification `sso`, pont SSO `app_oidc`, URL d'entrée `https://librechat.<domaine>/oauth/openid`.
3. `.env` de LibreChat :

```
DOMAIN_CLIENT=https://librechat.<domaine>
DOMAIN_SERVER=https://librechat.<domaine>
OPENID_ISSUER=https://<keycloak>/realms/<realm>
OPENID_CLIENT_ID=librechat
OPENID_CLIENT_SECRET=...
OPENID_SESSION_SECRET=<aléatoire>
OPENID_CALLBACK_URL=/oauth/openid/callback
OPENID_SCOPE=openid profile email
OPENID_AUTO_REDIRECT=true     # seulement si OpenID est la seule méthode de connexion
ALLOW_SOCIAL_LOGIN=true
ALLOW_EMAIL_LOGIN=false
ALLOW_REGISTRATION=false
```

Points à vérifier :
- `TRUST_PROXY=1` (valeur par défaut) convient quand le seul proxy devant LibreChat est le nginx du bastion ; `2` si LibreChat a son propre nginx devant l'API (`deploy-compose.yml`).
- Si `OPENID_ISSUER` est refusé, essayez l'adresse `.../.well-known/openid-configuration`.
- Une déconnexion dans LibreChat seul ne ferme pas la session du bastion ni celle de Keycloak : revenir sur l'adresse reconnecte sans question. La déconnexion du portail coupe l'accès.
