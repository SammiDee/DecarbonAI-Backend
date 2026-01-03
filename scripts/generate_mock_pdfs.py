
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

def main():
    parser = argparse.ArgumentParser(description="Generate mock invoices/receipts PDF.")
    parser.add_argument("--noise", type=float, default=0.2, help="Noise level (0.0 to 1.0)")
    parser.add_argument("--output", type=str, default="data/input_mocks", help="Output directory")
    
    args = parser.parse_args()
    
    mocker = PDFMocker(args.output, args.noise)
    
    print(f"Generating Reconcilable Documents matching 'data/bouttemy_ledger.csv'...")
    
    # =====================================================
    # EXISTING ENTRIES (January - March 2023)
    # =====================================================
    
    # 1. EDF Bill (Reconciles with 2023-01-20 / 1200.50 EUR)
    f1 = mocker.create_edf_bill("20/01/2023", kwh_amount=6000, total_eur=1200.50)
    print(f"Created {f1} (Matches Ledger EDF Janvier)")

    # 2. TotalEnergies (Reconciles with 2023-03-12 / 600.00 EUR)
    f2 = mocker.create_fuel_bill("12/03/2023", liters=414, total_eur=600.00)
    print(f"Created {f2} (Matches Ledger TOTAL Carburant)")
    
    # 3. SMURFIT KAPPA (Reconciles with 2023-02-05 / 3200.00 EUR)
    f3 = mocker.create_delivery_note("05/02/2023", "SMURFIT KAPPA", "Cartons d'emballage", 2000) # 2 Tonnes
    print(f"Created {f3} (Matches Ledger SMURFIT Février)")
    
    # 4. VILMORIN (Reconciles with 2023-02-10 / 850.00 EUR)
    f4 = mocker.create_delivery_note("10/02/2023", "VILMORIN", "Semences Endives", 150) # 150 kg
    print(f"Created {f4} (Matches Ledger VILMORIN)")
    
    # =====================================================
    # NEW ENTRIES (Extended Dataset)
    # =====================================================
    
    # 5. YARA FRANCE - Engrais NPK (2023-01-25 / 1800 EUR)
    f5 = mocker.create_delivery_note("25/01/2023", "YARA FRANCE", "Engrais NPK 15-15-15", 800) # 800 kg
    print(f"Created {f5} (Matches Ledger YARA)")
    
    # 6. RAJA - Film plastique (2023-02-15 / 450 EUR)
    f6 = mocker.create_delivery_note("15/02/2023", "RAJA", "Film étirable palette", 120) # 120 kg
    print(f"Created {f6} (Matches Ledger RAJA)")
    
    # 7. PALETTES DU NORD (2023-02-20 / 780 EUR)
    f7 = mocker.create_delivery_note("20/02/2023", "PALETTES DU NORD", "Palettes bois EUR", 200) # ~200 units = poids fictif
    print(f"Created {f7} (Matches Ledger PALETTES)")
    
    # 8. TOTAL ENERGIES - GNR Tracteur (2023-03-20 / 1450 EUR)
    f8 = mocker.create_fuel_bill("20/03/2023", liters=1000, total_eur=1450.00)
    print(f"Created {f8} (Matches Ledger TOTAL GNR)")
    
    # 9. BAYER AGRI - Phytosanitaires (2023-04-10 / 620 EUR)
    f9 = mocker.create_delivery_note("10/04/2023", "BAYER AGRI", "Herbicide sélectif", 25) # 25 L
    print(f"Created {f9} (Matches Ledger BAYER)")
    
    # 10. EDF Mai (2023-05-01 / 1350 EUR)
    f10 = mocker.create_edf_bill("01/05/2023", kwh_amount=7200, total_eur=1350.00)
    print(f"Created {f10} (Matches Ledger EDF Mai)")
    
    # 11. SMURFIT KAPPA Mai (2023-05-20 / 2800 EUR)
    f11 = mocker.create_delivery_note("20/05/2023", "SMURFIT KAPPA", "Cartons d'emballage", 1800) # 1.8 Tonnes
    print(f"Created {f11} (Matches Ledger SMURFIT Mai)")
    
    # 12. KLASMANN - Terreau (2023-06-01 / 950 EUR)
    f12 = mocker.create_delivery_note("01/06/2023", "KLASMANN", "Terreau professionnel", 3000) # 3000 kg = 3 tonnes
    print(f"Created {f12} (Matches Ledger KLASMANN)")
    
    # 13. VEOLIA - Eau irrigation (2023-03-05 / 2100 EUR)
    f13 = mocker.create_water_bill("05/03/2023", m3_amount=850, total_eur=2100.00)
    print(f"Created {f13} (Matches Ledger VEOLIA)")
    
    # =====================================================
    # SERVICES (No physical doc - Monetary Estimate expected)
    # These DON'T have PDFs: LOXAM, KUHN, GROUPAMA, FIDUCIAL, GEODIS, ENGIE
    # =====================================================
    
    # Orphan PDF for testing
    f99 = mocker.create_delivery_note("01/04/2023", "UnknownSupplier", "Mystery Box", 10)
    print(f"Created {f99} (Orphan PDF)")

    print("Done.")

if __name__ == "__main__":
    main()
