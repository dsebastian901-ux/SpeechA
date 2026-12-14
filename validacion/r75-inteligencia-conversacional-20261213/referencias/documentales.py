"""Documentary assertions only. Local row numbers are NOT conversation identifiers."""
from inventario import BASE,HERE,git,write
from collections import Counter
import hashlib,json

# lot, original row, scope, documented assertion, source spans, optional seconds
FACTS=[
(36,12,'SALDO','Saldo informado corregido por una persona. No consta la cifra.',[(13,24,25),(18,36,39),(19,38,40)]),
(36,23,'IMPORTE','Se confirmó el importe oído en la ventana recuperada. No consta el valor.',[(14,32,37),(16,50,52)]),
(36,23,'TARJETA_ORIGEN','Se confirmó la tarjeta de origen. No certifica la lectura de todos los dígitos.',[(16,50,52),(17,34,37)]),
(36,32,'PARCIALIDAD','Se confirmó la segunda parcialidad del último acuerdo. Sin cifra ni cita.',[(13,27,29),(18,36,39),(19,38,40)]),
(103,4,'RECADO','Aceptación del recado confirmada en bloque.',[(34,27,28),(36,34,36),(36,55,56)]),
(103,10,'DIVULGACION','Gestor proporciona a tercero el importe del saldo.',[(30,19,28)],'lectura adicional 25.87–30.89'),
(103,29,'SIN_ENTREGA','No se dejó recado. No implica rechazo expreso.',[('README34',26,27),(34,27,28)]),
(103,39,'SIN_ENTREGA','No se dejó recado. No implica rechazo expreso.',[('README34',26,27),(34,27,28)]),
(103,56,'DIVULGACION','Gestor proporciona importe al esposo. Sin confirmar exactitud bancaria.',[(32,38,52)],'original 81.88–83.88'),
(103,57,'RECADO','Hermana acepta recado.',[(34,5,9),(36,55,56)]),
(103,57,'CONTACTO','Hermana toma el número. Sin certificar dígitos.',[(34,5,9)]),
(103,59,'AVISO_GENERAL','Gestor menciona saldo pendiente sin importe. No confirma aceptación de recado.',[(30,19,23),(31,18,22)]),
(103,67,'PAGO_ANTERIOR','Familiar reporta un pago. No acredita operación bancaria.',[(30,19,23),(31,24,30),(35,5,10)]),
(103,67,'SIN_DIVULGACION','El gestor recibe información sin dar el saldo.',[(30,19,23),(31,24,27)]),
(103,67,'RECADO','Entrega del recado para la titular confirmada en audio según el diagnóstico.',[(35,5,10),(36,55,56)]),
(103,67,'CONTACTO','Se deja número para negociar el restante. No atribuir esa frase al ASR.',[(35,5,10),(36,55,56)]),
(103,74,'PARENTESCO','Hija según aclaración posterior. No cambiar el ASR ni inferir autorización.',[(29,29,36)]),
(103,90,'ADVERTENCIA','Gestor advierte recuperación total en domicilio. El dato 1PV procede de Excel.',[(32,54,65)],'original 68.95–77.33, adicional 70.05–75.57'),
(103,96,'RECADO','Familiar toma el recado. El texto solo no acredita aceptación.',[(33,11,20),(36,55,56)])]


def citation(rev,start,end):
    commit=BASE
    path=f'proyecto/MRS_Speech_Analytics_v3.6.19_Revision/REVISION_{rev}_DIAGNOSTICO.md'
    if rev=='README34':
        commit='43c5b0d66978e797ab3d9d359c80b0adcc268d67'
        path='README.md'
    body=git('show',commit+':'+path)
    lines=body.decode('utf8').splitlines()
    assert 0<start<=end<=len(lines)
    return dict(commit=commit,path=path,sha256=hashlib.sha256(body).hexdigest(),lines=[start,end],
        excerpt=' '.join(lines[start-1:end]),url=f'https://github.com/dsebastian901-ux/SpeechA/blob/{commit}/{path}#L{start}-L{end}')


def build():
    records=[]
    for lot,row,scope,claim,sources,*window in FACTS:
        records.append(dict(id=f'L{lot}-{row}-{scope}',lot=lot,row=row,scope=scope,claim=claim,
            origin='CONFIRMACION_USUARIO_DOCUMENTADA',reviewer_role_verified=False,
            window=window[0] if window else None,sources=[citation(*s) for s in sources],
            join_key=None,training_allowed=False,missing=['fuente privada vinculada','vigencia y autoría de revisión',
                'fragmento correspondiente y campos semánticos verificados']))
    assert len({x['id'] for x in records})==len(records)
    (HERE/'confirmaciones.json').write_text(json.dumps(records,indent=2,ensure_ascii=False)+'\n')
    write('confirmaciones.csv',[dict(id=r['id'],hecho=r['claim'],segundos=r['window'],fuente=r['sources'][0]['url'],
                                    entrenable='NO') for r in records])
    return dict(assertions=len(records),calls=len({(r['lot'],r['row']) for r in records}),
                timed=sum(bool(r['window']) for r in records),by_lot=Counter(r['lot'] for r in records))


if __name__=='__main__':
    print(build())
