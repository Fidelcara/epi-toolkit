"""Genera `src/epitools/referencias/especies.csv` (especie -> grupo de especie).

Uso:
    python scripts/generar_tabla_especies.py ruta/infur_AAAAMMDD.xlsx

La tabla se construye con reglas sencillas sobre el nombre de la especie:
1. Nombres comunes y categorías domésticas de WAHIS (diccionario explícito).
2. Nombres científicos: se mira el género (primera palabra) o la familia
   (palabra acabada en "-idae" o "-inae") en listas de aves, mamíferos,
   anfibios y especies acuáticas.
3. Las especies acuáticas se separan en acuicultura (domésticas) y fauna
   acuática silvestre (sufijo "(fau)" o marcadas como silvestres).

Revisa siempre las especies que el script deja como "sin_clasificar".
"""

import sys
from pathlib import Path

import pandas as pd

# 1. Categorías domésticas y nombres comunes de WAHIS
EXPLICITAS = {
    "Swine": "porcino_domestico",
    "Sus scrofa": "jabali",
    "Sus barbatus": "jabali",
    "Suidae (incognita)": "jabali",
    "Cattle": "bovino",
    "Bovine": "bovino",
    "Buffaloes": "bovino",
    "Sheep": "ovino_caprino",
    "Goats": "ovino_caprino",
    "Sheep/goats (mixed herd)": "ovino_caprino",
    "Birds": "aves_corral",
    "Equidae (dom)": "equidos",
    "Bees": "abejas",
    "Dogs": "carnivoros_domesticos",
    "Cats": "carnivoros_domesticos",
    "Rabbits": "lagomorfos_domesticos",
    "Rabbits/hares (mixed group)": "lagomorfos_domesticos",
    "Camelidae (dom)": "camelidos",
    "Mustelidae (dom)": "otros_domesticos",
    "Cervidae (dom)": "otros_domesticos",
    "Al indeterminatum fau": "silvestre_indeterminado",
    "Pis indeterminatum": "acuicultura",
    "Pis indeterminatum fau": "fauna_acuatica_silvestre",
    "Crus indeterminatum fau": "fauna_acuatica_silvestre",
    "Mol indeterminatum": "acuicultura",
    "Amph indeterminatum fau": "anfibios",
    "Apidae (incognita)": "abejas",
}

# 2. Géneros y familias por grupo taxonómico
GENEROS_AVES = set(
    """
Accipiter Aechmophorus Aegolius Aix Alca Alle Alopochen Anas Anser Aquila Ardea Asio Aythya
Branta Bubo Bubulcus Bucephala Buteo Cairina Calidris Cathartes Cepphus Cerorhinca
Chloephaga Chroicocephalus Ciconia Circus Clangula Columba Copsychus Coragyps Corvus
Coscoroba Cyanocitta Cygnus Dendrocygna Dromaius Egretta Enicognathus Falco Fratercula
Fulica Fulmarus Gallinula Gallus Garrulus Geranoaetus Grus Gulosus Gypaetus Gyps
Haematopus Haliaeetus Hieraaetus Hydroprogne Ichthyaetus Larosterna Larus Leucophaeus
Lophodytes Macronectes Mareca Marmaronetta Meleagris Mergellus Mergus Milvago Milvus
Morus Netta Numenius Numida Nycticorax Parabuteo Passer Pavo Pelecanus Phalacrocorax
Phasianus Phoenicopterus Pica Platalea Plegadis Podiceps Puffinus Pygoscelis Rhea Rissa
Rynchops Scolopax Somateria Spheniscus Spizaetus Stercorarius Sterna Streptopelia Strix
Sturnus Sula Tachybaptus Tadorna Thalasseus Threskiornis Tringa Turdus Tyto Uria Vanellus
Acrocephalus Actitis Aethia Agapornis Alectoris Amazona Anhinga Anous Anthropoides
Apteryx Aptenodytes Ara Ardeola Arenaria Athene Balearica Bonasa Bombycilla Botaurus
Bucorvus Butorides Cacatua Callipepla Calonectris Caracara Carduelis Casuarius Catharacta
Chen Chenonetta Chlidonias Ciccaba Cinclus Cochlearius Colinus Coturnix Crex Cuculus
Cyanoramphus Cygnopsis Daption Delichon Dendragapus Diomedea Dryocopus Elanus Emberiza
Erithacus Eudocimus Eudyptes Eudyptula Falcipennis Ficedula Fregata Fringilla Gavia
Gelochelidon Glaucidium Gracula Gygis Haliastur Himantopus Hirundo Histrionicus Icterus
Ixobrychus Lagopus Lanius Leptoptilos Limosa Lophura Megaceryle Megascops Melanitta
Melopsittacus Mycteria Neophron Nettapus Nipponia Nyctea Oceanites Oceanodroma Otus Oxyura
Pandion Parus Pelecanoides Perdix Pernis Phaethon Phalaropus Philomachus Phoebastria
Phoenicoparrus Picus Plectropterus Pluvialis Podilymbus Polysticta Porphyrio Porzana
Psittacula Psittacus Pterodroma Rallus Recurvirostra Sarkidiornis Serinus Sitta Spatula
Strepera Sylvia Syrmaticus Tachyeres Tauraco Thalassarche Treron Troglodytes Tympanuchus
Upupa Urocolius Vultur Zenaida Zosterops Megadyptes Eolophus Trichoglossus Ardenna Quiscalus
Aegypius Microcarbo Ajaia Leucocarbo Ortalis Nannopterum Callonetta Gymnogyps Geronticus
Nymphicus Acridotheres Glossopsitta Sternula Charadrius Cyanoliseus Chrysolophus Struthio
Synthliboramphus Ploceus Sagittarius Microcarba Theristicus Cyanistes Dendrocopos Pyrrhula
Procellaria Clanga Urile Taeniopygia Spilornis Bostrychia Hieraaëtus Aratinga Diopsittaca
Nyctanassa Myiopsitta Pionus Gallinago Phylloscopus Columbina Buteogallus Pachyptila Furnarius
Sturnella Nestor Lathamus Gymnorhina Pycnonotus Cereopsis Pygochelidon Otidiphaps Ramphastos
Pteroglossus Brotogeris Harpactes Lalage Geopelia Junco Agelaius Xema Tachycineta Centrocercus
Amazonetta Piranga Euphagus Melospiza Passerculus Chondestes Calamospiza Tyrannus Eremophila
Caprimulgus Sarcoramphus Cyanocorax Catharus Anastomus Lonchura
""".split()
)

FAMILIAS_AVES = set(
    """
Accipitridae Alcidae Anatidae Anserinae Anhingidae Apodidae Ardeidae Bucerotidae
Burhinidae Caprimulgidae Cathartidae Charadriidae Ciconiidae Columbidae Corvidae Cuculidae
Diomedeidae Emberizidae Estrildidae Falconidae Fregatidae Fringillidae Gaviidae Gruidae
Haematopodidae Hirundinidae Icteridae Laridae Meleagrididae Motacillidae Muscicapidae
Numididae Odontophoridae Otididae Pandionidae Paridae Passeridae Pelecanidae
Phalacrocoracidae Phasianidae Phoenicopteridae Picidae Podicipedidae Procellariidae
Psittacidae Rallidae Recurvirostridae Scolopacidae Spheniscidae Stercorariidae Sternidae
Strigidae Struthionidae Sturnidae Sulidae Threskiornithidae Turdidae Tytonidae Anatinae
Aythyinae Cygninae Tadorninae Accipitrinae Larinae Sterninae Rheidae Casuariidae Laniidae
Dromaiidae Sylviidae Cracidae Bombycillidae Parulidae Passeriformes Strigiformes Galliformes
Anseriformes Charadriiformes Accipitriformes Falconiformes Columbiformes Psittaciformes
""".split()
)

GENEROS_MAMIFEROS = set(
    """
Alces Arctocephalus Axis Canis Capra Capreolus Cervus Dama Felis Gazella Hippopotamus
Hippotragus Lepus Loxodonta Lynx Martes Meles Melogale Mephitis Mirounga Mus Mustela
Neovison Nyctereutes Odocoileus Oryctolagus Otaria Ovis Panthera Phoca Procyon Pronolagus
Puma Saiga Sylvilagus Syncerus Tragelaphus Ursus Vulpes Acinonyx Aepyceros Ailurus Alcelaphus
Alopex Ammotragus Antidorcas Bison Bos Bubalus Callithrix Callorhinus Camelus Capricornis
Castor Cebus Cephalophus Ceratotherium Chlorocebus Connochaetes Crocuta Cynomys Damaliscus
Diceros Didelphis Eidolon Elaphurus Enhydra Equus Erinaceus Erignathus Eumetopias Funambulus
Genetta Giraffa Halichoerus Herpestes Hydrochoerus Hystrix Kobus Lama Leopardus Lontra Lutra
Lycaon Macaca Marmota Microtus Muntiacus Myotis Myocastor Nasua Oryx Otocyon Pan
Papio Phacochoerus Phocoena Potamochoerus Pteropus Pusa Rangifer Rattus Redunca Rousettus
Rupicapra Sciurus Suricata Sylvicapra Tadarida Taurotragus Tamias Taxidea 
Urocyon Vicugna Zalophus Prionailurus Paguma Mungos Ictonyx Galictis Eptesicus
Desmodus Delphinus Bradypus Ateles Alouatta Mazama Ozotoceros Hippocamelus Pudu Tayassu
Pecari Dasypus Tamandua Choloepus Phoca Monachus Ovibos Budorcas Naemorhedus Elephas Tursiops
Leptailurus Aonyx Gorilla Pekania Blastocerus Pseudois Calomyscus Raphicerus Odobenus Lagothrix
Myrmecophaga Mico Trichechus Saimiri Mandrillus Arctictis Peromyscus Procapra Cynocephalus
Dolichotis Macropus Catopuma Suncus Chaetophractus Sus
""".split()
)

FAMILIAS_MAMIFEROS = set(
    """
Bovidae Canidae Cervidae Delphinidae Equidae Erinaceidae Felidae Herpestidae Hominidae
Leporidae Muridae Mustelidae Otariidae Phocidae Procyonidae Pteropodidae Sciuridae
Suidae Ursidae Vespertilionidae Viverridae Cricetidae Chiroptera Camelidae Giraffidae
Macropodidae Phyllostomidae Molossidae Cercopithecidae Mephitidae Hippopotamidae
""".split()
)

GENEROS_ANFIBIOS = set(
    """
Salamandra Lissotriton Lissotron Triturus Ichthyosaura Pleurodeles Rana Lithobates Bufo
Xenopus Ambystoma Cynops Hynobius Andrias Bombina Pelophylax Litoria
""".split()
)

FAMILIAS_ANFIBIOS = set(
    """
Salamandridae Ranidae Bufonidae Hylidae Plethodontidae Ambystomatidae Pipidae
""".split()
)

GENEROS_ACUATICOS = set(
    """
Oncorhynchus Cyprinus Crassostrea Penaeus Oreochromis Salmo Cherax Litopenaeus
Austropotamobius Clarias Ostrea Tor Tridacna Metapenaeus Macrobrachium Astacus Labrus
Paralichthys Haliotis Mytilus Ruditapes Pecten Argopecten Saccostrea Pinctada
Procambarus Pacifastacus Scylla Portunus Fenneropenaeus Marsupenaeus Farfantepenaeus
Thymallus Salvelinus Esox Perca Sander Silurus Anguilla Carassius Ctenopharyngodon
Hypophthalmichthys Aristichthys Tinca Rutilus Abramis Leuciscus Barbus Gobio Scardinius
Dicentrarchus Sparus Pagrus Psetta Scophthalmus Solea Gadus Lates Epinephelus Seriola
Pangasius Ictalurus Micropterus Lepomis Acipenser Huso Channa Trichogaster Poecilia
Xiphophorus Danio Puntius Labeo Catla Cirrhinus Chanos Mugil Tilapia Sciaenops Larimichthys
Takifugu Plecoglossus Coregonus Hucho Brachymystax Cottus Gasterosteus Platichthys
Hippoglossus Anarhichas Cyclopterus Sebastes Merluccius Thunnus Engraulis Sardina
Clupea Sprattus Haliotis Crassostrea Venerupis Cerastoderma Mercenaria Mya Panopea
Homarus Nephrops Palinurus Panulirus Eriocheir Carcinus Callinectes Cancer Pandalus
Crangon Artemia Apostichopus Strongylocentrotus Paracentrotus Schilbe Meretrix Aplodinotus
Pomoxis Thalamita Caffrogobius Pterois Amphiprion Moxostoma Dorsoma Hepsetus Neogobius Morone
Stizostedion Ameiurus Rachycentron Perna Inimicus Apistogramma
""".split()
)

FAMILIAS_ACUATICAS = set(
    """
Salmonidae Portunidae Cichlidae Ostreidae Channidae Mochokidae Siluriformes Cyprinidae
Penaeidae Astacidae Mytilidae Veneridae Pectinidae
""".split()
)


def grupo_cientifico(nombre: str) -> str | None:
    """Devuelve el grupo taxonómico de un nombre científico o None si no se reconoce."""
    palabras = nombre.replace("(", " ").replace(")", " ").split()
    for palabra in (p.capitalize() for p in palabras):
        if palabra in GENEROS_AVES or palabra in FAMILIAS_AVES:
            return "aves"
        if palabra in GENEROS_MAMIFEROS or palabra in FAMILIAS_MAMIFEROS:
            return "mamiferos"
        if palabra in GENEROS_ANFIBIOS or palabra in FAMILIAS_ANFIBIOS:
            return "anfibios"
        if palabra in GENEROS_ACUATICOS or palabra in FAMILIAS_ACUATICAS:
            return "acuaticos"
    return None


def clasificar(nombre: str, silvestre: bool) -> str:
    """Asigna el grupo de especie a un nombre de WAHIS."""
    if nombre in EXPLICITAS:
        return EXPLICITAS[nombre]
    grupo = grupo_cientifico(nombre)
    # Otros súidos silvestres (Sus cebifrons, Sus philippensis...) van con el jabalí
    if nombre.split()[0] == "Sus" and silvestre:
        return "jabali"
    if grupo == "aves":
        return "aves_silvestres" if silvestre else "aves_corral"
    if grupo == "mamiferos":
        return "mamiferos_silvestres" if silvestre else "otros_domesticos"
    if grupo == "anfibios":
        return "anfibios"
    if grupo == "acuaticos":
        es_silvestre = silvestre or "(fau)" in nombre or nombre.endswith(" fau")
        return "fauna_acuatica_silvestre" if es_silvestre else "acuicultura"
    return "sin_clasificar"


def main(ruta: str) -> None:
    df = pd.read_excel(ruta, sheet_name=None)
    hoja = next(nombre for nombre in df if nombre.lower().startswith("infur"))
    datos = df[hoja]
    # Una especie se considera silvestre si la mayoría de sus filas lo son
    especies = datos.groupby("Species")["is_wild"].mean().gt(0.5)
    tabla = pd.DataFrame(
        {
            "species": especies.index,
            "grupo_especie": [clasificar(n, s) for n, s in especies.items()],
        }
    ).sort_values("species")
    salida = Path(__file__).parents[1] / "src" / "epitools" / "referencias" / "especies.csv"
    tabla.to_csv(salida, index=False)
    sin = tabla[tabla.grupo_especie == "sin_clasificar"]
    filas_sin = datos["Species"].isin(sin.species).mean() * 100
    print(f"{len(tabla)} especies; {len(sin)} sin clasificar ({filas_sin:.2f} % de las filas)")


if __name__ == "__main__":
    main(sys.argv[1])
