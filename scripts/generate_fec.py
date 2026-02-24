#!/usr/bin/env python3
import csv
import os

def generate_fec():
    output_dir = "data"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    output_path = os.path.join(output_dir, "bouttemy_fec.csv")

    headers = [
        "JournalCode", "JournalLib", "EcritureNum", "EcritureDate",
        "CompteNum", "CompteLib", "CompAuxNum", "CompAuxLib",
        "PieceRef", "PieceDate", "EcritureLib", "Debit",
        "Credit", "EcritureLet", "DateLet", "ValidDate",
        "Montantdevise", "Idevise"
    ]

    # Scenarios:
    # 1. Invoice ACH-26-001: Date: 2026-03-01. Supplier: AgriSemences SARL. HT: 4500.00, TVA (10%): 450.00, TTC: 4950.00. Account: 601100 (Achats semences).
    # 2. Invoice ACH-26-002: Date: 2026-05-15. Supplier: EngraisPhyto Pro. HT: 3000.00, TVA (20%): 600.00, TTC: 3600.00. Account: 602100 (Achats engrais).
    # 3. Invoice ACH-26-003: Date: 2026-10-10. Supplier: ETA des Flandres. HT: 2500.00, TVA (20%): 500.00, TTC: 3000.00. Account: 611000 (Sous-traitance).
    # 4. Invoice VEN-26-001: Date: 2026-11-05. Client: Coopérative Leroux. HT: 40000.00, TVA (5.5%): 2200.00, TTC: 42200.00. Account: 701100 (Ventes chicorée).

    rows = []
    
    def add_sale(ecriture_num, date_str, client_name, client_aux, piece_ref, account_num, account_lib, ht, tva_rate, description):
        tva = ht * tva_rate
        ttc = ht + tva
        date_fec = date_str.replace("-", "")
        # Client debit TTC
        rows.append(["VEN", "Ventes", ecriture_num, date_fec, "411000", "Clients", client_aux, client_name, piece_ref, date_fec, description, f"{ttc:.2f}".replace(".", ","), "0,00", "", "", date_fec, f"{ttc:.2f}".replace(".", ","), "EUR"])
        # Ventes credit HT
        rows.append(["VEN", "Ventes", ecriture_num, date_fec, account_num, account_lib, "", "", piece_ref, date_fec, description, "0,00", f"{ht:.2f}".replace(".", ","), "", "", date_fec, f"{ht:.2f}".replace(".", ","), "EUR"])
        # TVA collectée credit
        rows.append(["VEN", "Ventes", ecriture_num, date_fec, "445710", "TVA Collectée", "", "", piece_ref, date_fec, description, "0,00", f"{tva:.2f}".replace(".", ","), "", "", date_fec, f"{tva:.2f}".replace(".", ","), "EUR"])

    def add_purchase(ecriture_num, date_str, supplier_name, supplier_aux, piece_ref, account_num, account_lib, ht, tva_rate, description):
        tva = ht * tva_rate
        ttc = ht + tva
        date_fec = date_str.replace("-", "")
        # Supplier credit TTC
        rows.append(["ACH", "Achats", ecriture_num, date_fec, "401000", "Fournisseurs", supplier_aux, supplier_name, piece_ref, date_fec, description, "0,00", f"{ttc:.2f}".replace(".", ","), "", "", date_fec, f"{ttc:.2f}".replace(".", ","), "EUR"])
        # Achat debit HT
        rows.append(["ACH", "Achats", ecriture_num, date_fec, account_num, account_lib, "", "", piece_ref, date_fec, description, f"{ht:.2f}".replace(".", ","), "0,00", "", "", date_fec, f"{ht:.2f}".replace(".", ","), "EUR"])
        # TVA déductible debit
        rows.append(["ACH", "Achats", ecriture_num, date_fec, "445660", "TVA Déductible", "", "", piece_ref, date_fec, description, f"{tva:.2f}".replace(".", ","), "0,00", "", "", date_fec, f"{tva:.2f}".replace(".", ","), "EUR"])

    # Generating the scenarios
    add_purchase("1001", "2026-03-01", "AgriSemences SARL", "401AGR", "ACH-26-001", "601100", "Achats semences", 4500.00, 0.10, "Achat de semences d'endives")
    add_purchase("1002", "2026-05-15", "EngraisPhyto Pro", "401PHY", "ACH-26-002", "602100", "Achats engrais", 3000.00, 0.20, "Achat d'engrais NPK")
    add_purchase("1003", "2026-10-10", "ETA des Flandres", "401ETA", "ACH-26-003", "611000", "Sous-traitance", 2500.00, 0.20, "Prestation d'arrachage endives")
    
    # New utility scenarios (Electricity, Water, Gasoil)
    add_purchase("1004", "2026-06-01", "EDF Entreprises", "401EDF", "FAC-EDF-06", "606110", "Achat électricité", 1200.00, 0.20, "Électricité Chambre de forçage")
    add_purchase("1005", "2026-07-05", "Veolia Eau", "401VEO", "FAC-VEO-07", "606500", "Achat eau", 850.00, 0.055, "Eau irrigation et lavage")
    
    # Utilities (Water/Electricity purposely omitted to force the Ademe AI Forçage Gap Analysis)
    add_purchase("1006", "2026-08-12", "Total Energies", "401TOT", "FAC-TOT-08", "606200", "Achat carburant", 1500.00, 0.20, "GNR Tracteur")
    
    # Restored "Fourniture de Bureau" that the user liked
    add_purchase("1007", "2026-09-20", "Bureau Vallée", "401BUR", "FAC-BUR-09", "606400", "Fournitures administratives", 250.00, 0.20, "Fourniture de bureaux")

    # Obscure expense to trigger monetary fallback and validation queue mapping for expert testing
    add_purchase("1008", "2026-09-21", "Prestataire Exotique", "401EXO", "FAC-EXO-09", "613200", "Locations immobilières", 500.00, 0.20, "Location machine très spécifique et introuvable")

    add_sale("2001", "2026-11-05", "Coopérative Leroux", "411LER", "VEN-26-001", "701100", "Ventes produites", 40000.00, 0.055, "Vente récolte endives")

    with open(output_path, "w", newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile, delimiter='|')
        writer.writerow(headers)
        writer.writerows(rows)

    print(f"Generated {len(rows)} FEC lines at {output_path}")

if __name__ == "__main__":
    generate_fec()
