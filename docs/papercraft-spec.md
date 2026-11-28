# Especificação Papercraft Stop-Motion (`rea-video-studio`)

Este guia documenta a anatomia visual e técnica usada para converter fotos reais em bonecos articulados de papel e animá-los em sincronia musical.

## 1. Camadas do Palco 2.5D

- **Z0 (`Cartolina + Mesa`):** Ciclorama com interpolação `in oklab` (Dia → Pôr do Sol → Anoitecer) + chão cinza-quente com vinheta de softbox.
- **Z1 (`Morros & Pipas`):** Silhuetas facetadas de montanhas, nuvens duplas suspensas por fios visíveis e pipas com rabiolas de papel de seda (`dof-far`).
- **Z2 (`Laje & Papelão`):** Casinhas em camadas com telhado ondulado, janelas vazadas que acendem no entardecer e luzinhas bokeh.
- **Z3 (`Varal + Pregadores`):** Roupas recortadas presas por mini pregadores de madeira que balançam no vento.
- **Z4 (`Banda + Estrela Papercraft`):** Tapete de feltro com costura creme + personagens articulados por pivô (pernas, quadril, tronco, cabeça, braços e **kit de 5 bocas recortadas**).
- **Z5 (`Vasos + Placas`):** Vasos dobrados no primeiro plano + placa fixa com capa + cartão de letra pendurado com física de pêndulo e fita crepe.

## 2. Pipeline Foto Real → Papercraft

1. **No Navegador (`examples/paper_stage_demo.html`):**
   - Clique em `📷 Enviar Foto Real` e `🎵 Enviar Música (MP3/WAV)`.
   - A foto passa por recorte poligonal de tesoura, posterização Canson, contorno carvão e borda branca *die-cut* (`#faf4e8`), sendo montada na hora na cabeça articulada da Estrela.
2. **Na Linha de Comando (Renderização `.mp4` em Alta Definição):**
   ```powershell
   # Apenas converter foto real em PNG recortado estilo cartolina 300g
   .\.venv\Scripts\python.exe scripts\photo_to_papercraft.py assets\minha_foto.jpg -o assets\meu_recorte.png

   # Gerar vídeo MP4 9:16 completo cantando, tocando e dançando sincronizado à música!
   .\.venv\Scripts\python.exe scripts\render_papercraft_mp4.py --photo assets\minha_foto.jpg --audio inbox\musica.mp3 -o remakes\show_papercraft.mp4
   ```
