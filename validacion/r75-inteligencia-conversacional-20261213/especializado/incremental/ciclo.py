"""Train a candidate in a private version store. Never change selection here."""
from hechos import Path,sys,json,require
from control import verify,compare,fingerprint
from actualizar import fit


def candidate(base,private,review,name):
    store=private/'modelos'
    history=json.loads((store/'experimental.json').read_text())
    parent=store/history[-1]['version']
    require(verify(parent)==history[-1]['hash'],'Versión seleccionada alterada')
    require(name.isascii() and name.isalnum(),'Versión inválida')
    child=store/name
    checksum=fingerprint(review)
    fit(child,base,base/'secuencia.onnx',private/'vectors',parent,review,private)
    require(fingerprint(review)==checksum,'La auditoría cambió durante el proceso')
    report=compare(base,parent,child)
    report['audit_sha256']=checksum
    (child/'control.json').write_text(json.dumps(report,indent=2))
    return report


if __name__=='__main__':
    models,private,review,name=sys.argv[1:]
    print(json.dumps(candidate(Path(models),Path(private),Path(review),name),indent=2))
