"""Consolidate sufficient statistics without replaying examples or changing architecture."""
from actualizar import Relation,np,export,BASE_SHA,sha_file
from hechos import Path,sys,json,require,digest,FIELDS,HERE
from control import verify


def merge(base,parent,expanded,extra,dest):
    require(not dest.exists(),'Destino ocupado')
    for source,child in [(parent,expanded),(expanded,extra)]:
        require(verify(source)==json.loads((child/'version.json').read_text())['previous'],'Cadena inválida')
    verify(extra)
    records=[json.loads((p/'registro.json').read_text()) for p in [parent,expanded,extra]]
    require(all(r['origin']=='synthetic' for r in records[-1].values()),'Solo para incrementos sintéticos')
    require(all(all(b[k]==v for k,v in a.items()) for a,b in zip(records,records[1:])),'Reemplazo indebido')
    # Reduce total synthetic leverage, especially the small correlated reinforcement set.
    factors=[.25,.06]
    for token,r in records[-1].items():
        if token not in records[0]:
            r['weight']*=factors[int(token not in records[1])]
    def aggregate(key):
        data=[]
        for folder in (parent,expanded,extra):
            with np.load(folder/'estado.npz',allow_pickle=False) as z:
                data.append(z[key])
        return data[0]+sum(w*(b-a) for w,a,b in zip(factors,data,data[1:]))
    encoder=json.loads((parent/'version.json').read_text())['encoder']
    contract=digest([FIELDS,encoder,BASE_SHA,sha_file(HERE/'hechos.py'),sha_file(HERE/'actualizar.py')])
    summary=export(Relation(base),dest,parent,contract,encoder,aggregate('gram'),aggregate('rhs'),
                   records[-1],len(records[-1])-len(records[0]),0,0)
    summary.update(deltas=[verify(expanded),verify(extra)],factors=factors)
    (dest/'version.json').write_text(json.dumps(summary,indent=2))
    return summary


if __name__=='__main__':
    print(json.dumps(merge(*map(Path,sys.argv[1:])),indent=2))
