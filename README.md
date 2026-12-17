# Onavan-skill

Pas je Onavan-website en webshop aan door het gewoon te vragen, in **Claude Code** of **Codex**.
Pagina's, menu, header, footer, huisstijl, blog, foto's, producten en categorieën. Meerdere websites
naast elkaar kan.

Je hebt per website een **adres en sleutel** nodig. De eigenaar maakt die in het CMS onder
*Instellingen > Claude Code* en bepaalt wat de sleutel mag. Dit project geeft zelf geen toegang tot
iets.

## Installeren

### Claude Code

```bash
claude plugin marketplace add hesselinggianni/onavan-skill
claude plugin install onavan-site@onavan
```

### Codex

```bash
codex plugin marketplace add hesselinggianni/onavan-skill
codex plugin add onavan-site@onavan
```

Start daarna een nieuwe sessie en zeg: *"Koppel mijn Onavan-website."* Je krijgt dan de opdracht die
je zelf in je terminal uitvoert; die vraagt de sleutel verborgen. Deel de sleutel nooit in een chat.

## Bijwerken

### Claude Code

```bash
claude plugin marketplace update onavan
claude plugin update onavan-site@onavan
```

### Codex

```bash
codex plugin marketplace upgrade onavan
codex plugin add onavan-site@onavan
```

## Een nieuwe versie uitbrengen (voor Onavan)

1. Pas `skills/onavan-site/` aan.
2. Hoog `version` op in `.claude-plugin/plugin.json` en schrijf de wijziging in `CHANGELOG.md`.
   Zonder nieuw versienummer krijgen gebruikers de update niet.
3. Commit en push naar `main`.
