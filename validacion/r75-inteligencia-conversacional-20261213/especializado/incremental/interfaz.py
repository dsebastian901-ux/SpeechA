from hechos import HERE,Path,sys,rows,json,FIELDS


def render(queue,output):
    payload=json.dumps(dict(rows=list(rows(queue)),fields=FIELDS,guides=json.loads((HERE/'guias.json').read_text())),ensure_ascii=True).replace('<',r'\u003c')
    with output.open('x',encoding='utf8') as f:
        f.write((HERE/'revision.html').read_text(encoding='utf8').replace('/*DATA*/null',payload))
    output.chmod(0o600)


if __name__=='__main__':
    render(Path(sys.argv[1]),Path(sys.argv[2]))
