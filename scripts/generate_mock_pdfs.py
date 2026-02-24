
import argparse
import random
import os
import datetime
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm

def ensure_dir(d):
    if not os.path.exists(d):
        os.makedirs(d)

class PDFMocker:
    def __init__(self, output_dir, noise_level=0.0):
        self.output_dir = output_dir
        self.noise_level = noise_level
        ensure_dir(output_dir)

    def _draw_noise(self, c, width, height):
        """Add varied noise effects based on noise_level"""
        if self.noise_level <= 0:
            return

        # 1. Random Dots (Speckles)
        # Intensity scales with noise_level
        num_dots = int(2000 * self.noise_level)
        for _ in range(num_dots):
            x = random.uniform(0, width)
            y = random.uniform(0, height)
            r = random.uniform(0.1, 1.5)
            # Gray scale, not purely black
            gray = random.uniform(0, 0.5)
            c.setFillColor(colors.Color(gray, gray, gray))
            c.circle(x, y, r, fill=1, stroke=0)

        # 2. Scratches (Lines)
        num_lines = int(20 * self.noise_level)
        for _ in range(num_lines):
            x1 = random.uniform(0, width)
            y1 = random.uniform(0, height)
            length = random.uniform(10, 100)
            angle = random.uniform(0, 360)
            # Minimal thickness
            c.setLineWidth(random.uniform(0.1, 0.5))
            c.setStrokeColor(colors.Color(0.2, 0.2, 0.2, alpha=0.5))
            c.line(x1, y1, x1 + length, y1 + length) # Simple diag/random line

    def _apply_rotation(self, c):
        """Slight rotation to simulate skew"""
        if self.noise_level > 0.1:
            angle = random.uniform(-2.0, 2.0) * self.noise_level
            # Rotate around center
            c.translate(A4[0]/2, A4[1]/2)
            c.rotate(angle)
            c.translate(-A4[0]/2, -A4[1]/2)

    def create_edf_bill(self, date_str, kwh_amount, total_eur):
        safe_date = date_str.replace("/", "-")
        filename = f"EDF_{safe_date}_{self.noise_level}.pdf"
        path = os.path.join(self.output_dir, filename)
        
        c = canvas.Canvas(path, pagesize=A4)
        width, height = A4
        
        # Transformations
        c.saveState()
        self._apply_rotation(c)
        
        # Header
        c.setFont("Helvetica-Bold", 24)
        c.setFillColor(colors.blue)
        c.drawString(2*cm, height - 3*cm, "EDF Entreprises")
        
        c.setFont("Helvetica", 10)
        c.setFillColor(colors.black)
        c.drawString(2*cm, height - 4*cm, "Lieu de consommation: 62000 ARRAS - Rue des Endives")
        c.drawString(14*cm, height - 3*cm, f"Facture N° {random.randint(100000, 999999)}")
        c.drawString(14*cm, height - 3.5*cm, f"Date: {date_str}")

        # Body
        c.line(2*cm, height - 6*cm, 19*cm, height - 6*cm)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(2*cm, height - 7*cm, "Détail de votre consommation")
        
        c.setFont("Helvetica", 11)
        c.drawString(2*cm, height - 8*cm, "Période: 01/01/2024 - 31/01/2024")
        c.drawString(2*cm, height - 9*cm, "Consommation Électricité (Standard)")
        c.drawString(15*cm, height - 9*cm, f"{kwh_amount} kWh")
        
        # Total
        c.setFont("Helvetica-Bold", 14)
        c.drawString(10*cm, height - 12*cm, "Montant Total HT")
        c.drawString(16*cm, height - 12*cm, f"{total_eur:.2f} €")
        
        # Noise
        self._draw_noise(c, width, height)
        
        c.restoreState()
        c.save()
        return path

    def create_water_bill(self, date_str, m3_amount, total_eur):
        """Create a water utility bill (Veolia style)."""
        safe_date = date_str.replace("/", "-")
        filename = f"VEOLIA_{safe_date}_{self.noise_level}.pdf"
        path = os.path.join(self.output_dir, filename)
        
        c = canvas.Canvas(path, pagesize=A4)
        width, height = A4
        
        c.saveState()
        self._apply_rotation(c)
        
        # Header
        c.setFont("Helvetica-Bold", 24)
        c.setFillColor(colors.Color(0, 0.5, 0.8))  # Blue
        c.drawString(2*cm, height - 3*cm, "VEOLIA EAU")
        
        c.setFont("Helvetica", 10)
        c.setFillColor(colors.black)
        c.drawString(2*cm, height - 4*cm, "Facture d'eau - Usage Professionnel")
        c.drawString(14*cm, height - 3*cm, f"Facture N° {random.randint(100000, 999999)}")
        c.drawString(14*cm, height - 3.5*cm, f"Date: {date_str}")

        # Body
        c.line(2*cm, height - 6*cm, 19*cm, height - 6*cm)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(2*cm, height - 7*cm, "Relevé de consommation")
        
        c.setFont("Helvetica", 11)
        c.drawString(2*cm, height - 8.5*cm, "Compteur: 62-ARR-0042")
        c.drawString(2*cm, height - 9.5*cm, "Eau potable réseau")
        c.drawString(12*cm, height - 9.5*cm, f"{m3_amount} m³")
        
        # Total
        c.setFont("Helvetica-Bold", 14)
        c.drawString(10*cm, height - 12*cm, "Montant Total TTC")
        c.drawString(16*cm, height - 12*cm, f"{total_eur:.2f} €")
        
        self._draw_noise(c, width, height)
        c.restoreState()
        c.save()
        return path

    def create_fuel_bill(self, date_str, liters, total_eur):
        safe_date = date_str.replace("/", "-")
        filename = f"TOTAL_{safe_date}_{self.noise_level}.pdf"
        path = os.path.join(self.output_dir, filename)
        
        c = canvas.Canvas(path, pagesize=A4)
        width, height = A4
        
        c.saveState()
        self._apply_rotation(c)
        
        # Header
        c.setFont("Helvetica-Bold", 28)
        c.setFillColor(colors.red)
        c.drawString(2*cm, height - 3*cm, "TotalEnergies")
        
        c.setFont("Helvetica", 10)
        c.setFillColor(colors.black)
        c.drawString(2*cm, height - 4*cm, "Livraison Fioul / GNR")
        c.drawString(14*cm, height - 3*cm, f"Facture N° {random.randint(100000, 999999)}")
        c.drawString(14*cm, height - 3.5*cm, f"Date: {date_str}")
        
        # Table-ish
        y = height - 8*cm
        c.setFont("Helvetica-Bold", 12)
        c.drawString(2*cm, y, "Produit")
        c.drawString(8*cm, y, "Quantité")
        c.drawString(12*cm, y, "PU")
        c.drawString(16*cm, y, "Total TTC")
        
        y -= 1*cm
        c.setFont("Helvetica", 11)
        c.drawString(2*cm, y, "GNR Grand Froid")
        c.drawString(8*cm, y, f"{liters} Litres")
        c.drawString(12*cm, y, "1.45 €/L")
        c.drawString(16*cm, y, f"{total_eur:.2f} €")
        
        self._draw_noise(c, width, height)
        c.restoreState()
        c.save()
        return path

    def create_delivery_note(self, date_str, supplier, product, weight_kg):
        safe_date = date_str.replace("/", "-")
        filename = f"BON_{supplier}_{safe_date}_{self.noise_level}.pdf"
        path = os.path.join(self.output_dir, filename)
        
        c = canvas.Canvas(path, pagesize=A4)
        width, height = A4
        
        c.saveState()
        self._apply_rotation(c)
        
        # Header
        c.setFont("Courier-Bold", 20)
        c.setFillColor(colors.black)
        c.drawString(2*cm, height - 3*cm, f"{supplier} SA")
        
        c.setFont("Courier", 12)
        c.drawString(9*cm, height - 3*cm, "BON DE LIVRAISON")
        c.drawString(15*cm, height - 4*cm, f"Date: {date_str}")
        
        c.rect(1.8*cm, height - 10*cm, 16*cm, 4*cm, stroke=1, fill=0)
        
        c.drawString(2.5*cm, height - 7*cm, f"Marchandise: {product}")
        c.drawString(2.5*cm, height - 8*cm, f"Poids Net: {weight_kg} kg")
        if weight_kg > 1000:
            c.drawString(10*cm, height - 8*cm, f"({weight_kg/1000:.2f} Tonnes)")
            
        c.drawString(2.5*cm, height - 9*cm, "Visa Transporteur: [Signé]")
        
        self._draw_noise(c, width, height)
        c.restoreState()
        c.save()
        return path

    def create_standard_invoice(self, date_str, issuer, client, invoice_num, items, total_ht, tva_rate, total_tva, total_ttc):
        safe_date = date_str.replace("/", "-")
        filename = f"{invoice_num}_{self.noise_level}.pdf"
        path = os.path.join(self.output_dir, filename)
        
        c = canvas.Canvas(path, pagesize=A4)
        width, height = A4
        
        c.saveState()
        self._apply_rotation(c)
        
        # Header - Issuer
        c.setFont("Helvetica-Bold", 20)
        c.setFillColor(colors.black)
        c.drawString(2*cm, height - 3*cm, issuer)
        
        # Header - Client
        c.setFont("Helvetica", 12)
        c.drawString(12*cm, height - 4*cm, "Facturé à:")
        c.setFont("Helvetica-Bold", 12)
        c.drawString(12*cm, height - 4.5*cm, client)
        
        # Invoice Info
        c.setFont("Helvetica", 10)
        c.drawString(2*cm, height - 5*cm, f"Facture N°: {invoice_num}")
        c.drawString(2*cm, height - 5.5*cm, f"Date: {date_str}")
        
        # Table Header
        y = height - 8*cm
        c.setFont("Helvetica-Bold", 10)
        c.drawString(2*cm, y, "Description")
        c.drawString(10*cm, y, "Qté")
        c.drawString(13*cm, y, "PU HT")
        c.drawString(16*cm, y, "Total HT")
        c.line(2*cm, y - 0.2*cm, 19*cm, y - 0.2*cm)
        
        # Items
        y -= 1*cm
        c.setFont("Helvetica", 10)
        for item in items:
            desc, qty, pu, line_ht = item
            c.drawString(2*cm, y, desc)
            c.drawString(10*cm, y, str(qty))
            c.drawString(13*cm, y, f"{pu:.2f} €")
            c.drawString(16*cm, y, f"{line_ht:.2f} €")
            y -= 0.6*cm
            
        c.line(2*cm, y, 19*cm, y)
        
        # Totals
        y -= 1*cm
        c.setFont("Helvetica-Bold", 10)
        c.drawString(12*cm, y, "Total HT:")
        c.drawString(16*cm, y, f"{total_ht:.2f} €")
        y -= 0.6*cm
        c.drawString(12*cm, y, f"TVA ({(tva_rate*100):.1f}%):")
        c.drawString(16*cm, y, f"{total_tva:.2f} €")
        y -= 0.6*cm
        c.setFont("Helvetica-Bold", 12)
        c.drawString(12*cm, y, "Total TTC:")
        c.drawString(16*cm, y, f"{total_ttc:.2f} €")
        
        self._draw_noise(c, width, height)
        c.restoreState()
        c.save()
        return path

def main():
    parser = argparse.ArgumentParser(description="Generate mock invoices/receipts PDF.")
    parser.add_argument("--noise", type=float, default=0.2, help="Noise level (0.0 to 1.0)")
    parser.add_argument("--output", type=str, default="data/input_mocks", help="Output directory")
    
    args = parser.parse_args()
    
    mocker = PDFMocker(args.output, args.noise)
    
    print(f"Generating Reconcilable Documents matching the new FEC setup...")
    
    # 1. Invoice ACH-26-001 (Supplier: AgriSemences SARL)
    items1 = [("Semences d'endives (variété X)", 50, 90.00, 4500.00)]
    f1 = mocker.create_standard_invoice("01/03/2026", "AgriSemences SARL", "Bouttemy Endives", "ACH-26-001", items1, 4500.00, 0.10, 450.00, 4950.00)
    print(f"Created {f1}")

    # 2. Invoice ACH-26-002 (Supplier: EngraisPhyto Pro)
    items2 = [("Engrais NPK 15-15-15", 30, 100.00, 3000.00)]
    f2 = mocker.create_standard_invoice("15/05/2026", "EngraisPhyto Pro", "Bouttemy Endives", "ACH-26-002", items2, 3000.00, 0.20, 600.00, 3600.00)
    print(f"Created {f2}")

    # 3. Invoice ACH-26-003 (Supplier: ETA des Flandres)
    items3 = [("Prestation d'arrachage - Hectares", 10, 250.00, 2500.00)]
    f3 = mocker.create_standard_invoice("10/10/2026", "ETA des Flandres", "Bouttemy Endives", "ACH-26-003", items3, 2500.00, 0.20, 500.00, 3000.00)
    print(f"Created {f3}")

    # 4. Invoice VEN-26-001 (Client: Coopérative Leroux)
    items4 = [("Récolte racines d'endives (Tonnes)", 200, 200.00, 40000.00)]
    f4 = mocker.create_standard_invoice("05/11/2026", "Bouttemy Endives", "Coopérative Leroux", "VEN-26-001", items4, 40000.00, 0.055, 2200.00, 42200.00)
    print(f"Created {f4}")

    # 5. Utilis Bill EDF
    f5 = mocker.create_edf_bill("01/06/2026", kwh_amount=6000, total_eur=1440.00)
    print(f"Created {f5}")

    # 6. Utility Bill Veolia
    f6 = mocker.create_water_bill("05/07/2026", m3_amount=500, total_eur=896.75)
    print(f"Created {f6}")

    # 7. Utility Bill Total Energies
    f7 = mocker.create_fuel_bill("12/08/2026", liters=1035, total_eur=1800.00)
    print(f"Created {f7}")

    print("Done generating 7 PDFs matching FEC scenarios.")

if __name__ == "__main__":
    main()
