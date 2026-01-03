import sys
import json
from pathlib import Path
from uuid import uuid4

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.core.graph import CarbonGraph
from src.domain.graph_schema import ProcessNode, ResourceNode

def main():
    # 1. Instancie le graphe
    graph = CarbonGraph()
    print("✅ Graphe instancié")

    # 2. Ajoute un ProcessNode ("Usine")
    factory = ProcessNode(id=uuid4(), label="Usine", properties={"type": "manufacturing"})
    graph.add_node(factory)
    print(f"✅ Node ajouté: {factory.label}")

    # 3. Ajoute un ResourceNode ("Électricité")
    electricity = ResourceNode(id=uuid4(), label="Électricité")
    graph.add_node(electricity)
    print(f"✅ Node ajouté: {electricity.label}")

    # 4. Connecte les deux (Usine -> Électricité ? Ou l'inverse ? Flow physique: Ressource -> Process ou Process -> Ressource ?)
    # Pour un input: Resource(Elec) -> Process(Usine). 
    # Pour un output: Process(Usine) -> Resource(Produit).
    # Disons input: 1000 kWh d'elec entrent dans l'usine.
    quantity = 1000.0
    unit = "kWh"
    graph.add_flow(source=electricity, target=factory, quantity=quantity, unit=unit)
    print(f"✅ Flux ajouté: {electricity.label} -> {factory.label} ({quantity} {unit})")

    # 5. Affiche le JSON de sortie
    output = graph.serialize()
    print("\n📊 Output JSON:")
    print(json.dumps(output, indent=2, default=str))

if __name__ == "__main__":
    main()
