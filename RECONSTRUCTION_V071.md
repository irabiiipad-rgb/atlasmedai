# V0.7.1 — Reconstruction des surfaces anatomiques
Prototype de recherche, sans diagnostic.
 
Le fichier viewer.html ouvre hors ligne dans un navigateur WebGL. Il montre les surfaces réellement extraites des masques DentalSegmentator V0.7, et non des modèles 3D décoratifs. La reconstruction utilise Marching Cubes à 0,5, maillage sans lissage, avec géométrie physique (origine, espacement, orientation). Les bords coupés du champ sont fermés artificiellement par le calcul : ils ne représentent pas les limites anatomiques. Le volume est le ROI public STS-3D-Tooth ROI_L_017 (Wang et al., DOI 10.1038/s41597-024-04306-9, CC BY 4.0), 115 × 115 × 172 voxels, 0,35 mm, environ 40 × 40 × 60 mm. Ce n'est pas une dentition complète.

- 4 surfaces DentalSegmentator, 272 594 triangles : maxillaire/crâne, mandibule, dents supérieures et inférieures.
- Pas de voxels prédits pour le canal mandibulaire sur cette zone : ne pas interpréter comme une absence anatomique.
- ToothSeg sémantique expérimental optionnel (102 720 triangles), sans numérotation ni correction d'instances.
- Rotation, zoom, vues prédéfinies, visibilité et transparence par groupe, onglet des coupes originales 2D.
- STL binaires indépendants, en coordonnées physiques LPS (mm). Pour superposition avec d'autres logiciels, vérifier la convention d'axes (LPS/RAS) et conserver les coordonnées. Aucun identifiant patient dans le STL.
- Il s'agit d'un rendu de surface segmentée et non d'un rendu volumétrique de toutes les intensités CT. Pas de quantification clinique ni de plan de traitement. Le retour DICOM de V0.6 n'est pas modifié : le STL ne remplace pas le DICOM SEG.

## Reproduction
```
python -m pip install -r requirements.txt
python mesh_viewer.py example/research-v07/model_layers.npz example/research-v07/viewer.html example/research-v071
python -m unittest discover -s tests -v
```
Three.js r160 est embarqué sous licence MIT (vendor/THREE-LICENSE.txt). Aucun téléchargement à l'ouverture.
