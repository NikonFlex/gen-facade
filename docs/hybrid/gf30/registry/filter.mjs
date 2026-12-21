export function select(rows,{kind,status,dir,version,usage,search=''}) {
  const query=search.trim().toLowerCase()
  return rows.filter(r=>
    (!kind || r.id.startsWith(kind)) && (!status || r.status===status) &&
    (!dir || String(r.dir)===dir) && (!version || r.versions.includes(version)) &&
    (!usage || r.usage===usage) &&
    (!query || [r.id,r.name,r.source,r.params].join(' ').toLowerCase().includes(query)))
}

export function restoreSelection(index,url,filters){
  const id=url.hash.slice(1)
  const record=index.get(id)
  const kind=url.searchParams.get('kind')??record?.id[0]??'D'
  const selection={...filters,kind}
  const outside=!!record&&!select([record],selection).length
  return {selection,record,outside}
}
