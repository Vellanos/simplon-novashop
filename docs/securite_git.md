# Protection des secrets Git

## Contrôles locaux

```bash
python3 scripts/install_security.py
python3 scripts/check_git.py
python3 scripts/check_git.py --staged
python3 scripts/check_git.py --history
.venv/bin/python -m pytest tests/test_git_security.py -q
```

Gitleaks 8.30.1 est installé dans `.local/tools/` après vérification du SHA-256 publié officiellement. Aucun contenu n'est envoyé à un service de détection. Le hook `.githooks/pre-commit` est activé dans la configuration Git locale, jamais globale. Il analyse le contenu exact de tout l'index. Un outil absent ou une erreur d'analyse bloque le contrôle.

Le contrôle par défaut analyse les fichiers suivis et les fichiers non suivis publiables, ainsi que l'index indépendamment de l'arbre de travail. Le mode historique examine les références de toutes les branches, tags et reflogs locaux ; exécuter `git fetch origin --tags` avant cet audit. Les références distantes supprimées, caches et forks ne sont pas accessibles par cette méthode.

Gitleaks est complété par des règles visant les littéraux sensibles, même fictifs, les mots de passe SQL et les URI PostgreSQL avec mot de passe incorporé. Les secrets locaux actifs sont comparés en mémoire. Les chemins et numéros de ligne sont affichés, jamais les valeurs. Les CSV restent analysés et versionnables ; aucune liste générale d'exclusion ou baseline masquant des alertes n'est ajoutée.

Les champs sensibles de `.env.example` restent vides. Les secrets effectifs sont générés par `scripts/configure.py` et conservés dans les configurations ignorées. Les exemples et tests ne doivent pas introduire de mot de passe constant.

## Constat sur l'historique examiné

Lors de l’audit initial, avant réécriture, deux commits étaient accessibles après actualisation des références. Le commit historique `24154fa56e0e`, remplacé par le nettoyage ciblé, contenait six valeurs de remplacement non vides dans `.env.example`, lignes 2, 4, 5, 6, 8 et 9. Elles ne sont pas les secrets générés localement. Ces valeurs ont été supprimées de la version actuelle, de l’index et de l’historique réécrit. Les deux commits initiaux et leur contenu fonctionnel sont conservés ; seul le fichier exemple a été corrigé. Aucun secret actif local ni détection Gitleaks n'a été retrouvé dans l'historique examiné.

Les noms de comptes techniques, les identifiants de clients fictifs, les noms de dépendances, les références aux variables et les associations utilisateur/rôle SimpleAuthManager ne constituent pas des mots de passe. Ils n'ont pas été masqués par des exclusions générales.

L’audit et la remédiation ciblée ont été validés avant la reprise du développement. Aucune rotation n’est justifiée par les seules valeurs de remplacement constatées. Le statut de clôture de l’alerte dans le service GitGuardian n’est pas attesté par les contrôles locaux. Toute nouvelle alerte impose une qualification distincte ; ne pas réutiliser un secret réellement exposé.

## Nettoyage de l'historique

Pour les seules valeurs de remplacement inutilisées, une réécriture n'est pas nécessaire pour protéger un accès actif. Elle reste possible pour l'hygiène de l'historique, après validation explicite.

Si un véritable secret est confirmé : identifier son propriétaire et les services dépendants ; préparer et tester sa rotation ; sauvegarder les références dans un emplacement local protégé ; travailler dans un clone dédié ; remplacer les seules valeurs confirmées dans toutes les références avec git-filter-repo ; rescanner puis comparer les références ; faire valider les réécritures et les mises à jour distantes avant tout force push. Les copies externes et éventuels caches doivent être traités séparément. Ne jamais placer un fichier de remplacement contenant d'anciens secrets dans le dépôt publiable.

Les commandes de contrôle ne réalisent aucune réécriture, révocation, rotation ou publication. Le nettoyage ciblé des anciens exemples a été effectué séparément après autorisation.

## Vérification ciblée de check_connections.py

Dans `scripts/check_connections.py`, les arguments `password` des lignes 7 et 14 proviennent exclusivement de `os.environ`. L'arbre de travail, l'index et le fichier de référence publié avant nettoyage dans `24154fa56e0e` sont identiques. Aucune valeur de mot de passe ni URI de connexion avec mot de passe incorporé n'y est constatée. Les libellés de comptes et noms de variables ne sont pas des secrets. Sur ce contenu, l’alerte signalée correspond à un faux positif probable. Le rapprochement exact avec la règle GitGuardian n’est pas documenté ; les contrôles locaux portent sur le code et l’historique réellement accessibles.
