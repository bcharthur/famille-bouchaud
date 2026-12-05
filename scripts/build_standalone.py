from pathlib import Path
import runpy
root=Path(__file__).resolve().parents[1]
runpy.run_path(str(root/'scripts/build.py'))
html=(root/'index.html').read_text(encoding='utf-8')
css=(root/'style.css').read_text(encoding='utf-8')
html=html.replace('<link rel="stylesheet" href="style.css">','<style>'+css+'</style>')
for f in ['data/genealogie.js','app.js']:
    js=(root/f).read_text(encoding='utf-8').replace('</script','<\\/script')
    html=html.replace('<script src="'+f+'"></script>','<script>'+js+'</script>')
out=root/'Famille_Bouchaud.html'
out.write_text(html,encoding='utf-8')
print('Build :',out.name,out.stat().st_size,'octets. Les justificatifs restent dans preuves/.')
