# DecarbonAI : Bilan Complet du POC & Roadmap MVP

Ce document centralise l'ensemble des travaux réalisés au cours de cette session de développement, les défis techniques résolus, et la vision pour transformer ce "Proof of Concept" (POC) en un produit minimum viable (MVP).

---

## 🚀 Réalisations Techniques & Fonctionnelles

### 1. Architecture Backend & Pipeline IA
*   **Analyse Asynchrone (Background Tasks)** : Migration d'un mode bloquant vers un mode asynchrone. L'IA travaille désormais en tâche de fond, permettant d'éviter les timeouts HTTP lors de gros imports (ex: Grand Livre comptable).
*   **Persistance d'État (State Persistence)** : Implémentation d'une sauvegarde automatique (`latest_state.json`) qui permet de conserver les résultats d'analyse et le graphe même après un redémarrage du serveur.
*   **Moteur de Calcul Carbone (AuditorAgent)** :
    *   **Unit Conversion Logic** : Ajout d'une logique de conversion monétaire intelligente. L'IA peut désormais convertir des dépenses en Euros (ex: Gaz, Electricité, GNR) en unités physiques (kWh, Litres) avant d'appliquer les facteurs d'émission ADEME, garantissant des totaux précis.
    *   **Standardisation des Flux** : Alignement de tous les liens du graphe sur l'unité `kgCO2e`.
    *   **Audit Pack CSV** : Génération d'un fichier CSV (`audit_pack.csv`) contenant le détail ligne par ligne de chaque calcul pour une traçabilité totale.

### 2. Front-End & Expérience Utilisateur (UX Premium)
*   **Dashboard Dynamique** : Les KPIs (impact total, anomalies) ne sont plus statiques mais calculés dynamiquement sur les données réelles de l'analyse.
*   **Composants de Visualisation** :
    *   **DonutChart.tsx** : Création de graphiques circulaires pour visualiser la répartition par **Scope (1, 2, 3)** et par **Type de Ressource (Gaz, Fret, etc.)**.
    *   **AnomaliesModal.tsx** : Une fenêtre modale "Premium" qui s'affiche automatiquement en cas de détection d'anomalies (outliers, incertitudes de mapping).
*   **Logique de Temps Réel** :
    *   **Polling de Statut** : Les pages "Import" et "Dashboard" interrogent le backend intelligemment pour rafraîchir l'interface dès que l'IA a terminé son travail.
    *   **Déclenchement sémantique** : Le popup d'anomalies est contextuel et peut apparaître sur n'importe quelle page du cockpit dès que l'audit est prêt.
*   **Mode Démo & Debug** :
    *   **Bouton Reset** : Nettoyage complet des données (fichiers, état, graphe) en un clic.
    *   **Flexibilité Login** : Modification du middleware pour permettre d'afficher la page de login à tout moment sans être bloqué par une session active.

### 3. Intelligence Artificielle (Agents)
*   **Auditor Agent** : Raffinement du prompt pour une meilleure classification hiérarchique des scopes et détection active des valeurs suspectes.
*   **Gap Analysis** : Première implémentation d'une détection automatique des lacunes de données (ex: facture manquante pour un mois donné).

---

## ⚠️ Défis et Problèmes Identifiés

*   **Déséquilibre Visuel** : Dans certains secteurs (ex: Agriculture), le Scope 3 est tellement prédominant que les Scopes 1 et 2 deviennent invisibles sur les graphiques à cause de l'échelle.
*   **Estimation de Prix** : La conversion monétaire repose sur des prix unitaires fixes (estimés pour le marché français). Une version future devra permettre de personnaliser ces prix ou de les extraire des factures.
*   **Densité du Graphe** : Le graphe Sankey peut devenir complexe à manipuler visuellement avec plus de 50 nœuds. Un système de filtrage par "Processus" est nécessaire.

---

## 🗺️ Roadmap : Le chemin vers le MVP

### Étape 1 : Human-in-the-loop (Le plus critique)
*   Permettre à l'auditeur humain de **corriger un mapping** suggéré par l'IA directement depuis l'interface.
*   Apprentissage continu : L'IA doit "apprendre" de ces corrections pour l'audit suivant ou pour les autres factures du même fournisseur.

### Étape 2 : Sécurité & Multi-Audits
*   Migration vers une **base de données relationnelle** (PostgreSQL) et vectorielle (Pinecone) pour gérer plusieurs clients et de gros volumes de documents.
*   Gestion multi-utilisateurs avec authentification sécurisée (Clerk ou Auth0).

### Étape 3 : Export et Conformité
*   Génération de **Rapports PDF Professionnels** certifiables, conformes aux exigences de l'ADEME (Bilan Carbone®) ou de l'ISO 14064.
*   Comparatif par année/période pour suivre la trajectoire de décarbonation.

### Étape 4 : Interactivité Avancée
*   Cliquer sur une branche du Sankey pour remonter instantanément à la **pièce comptable originale** (Preuve de calcul).
*   ChatBot IA contextuel : "Pourquoi mon poste Gaz a augmenté de 20% ce mois-ci ?" avec accès direct aux données.
