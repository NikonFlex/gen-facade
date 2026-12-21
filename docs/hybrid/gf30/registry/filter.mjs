export function select(rows,{kind,status,dir,version,usage,search=''}) {
  const query=search.trim().toLowerCase()
  return rows.filter(r=>
    (!kind || r.id.startsWith(kind)) && (!status || r.status===status) &&
    (!dir || String(r.dir)===dir) && (!version || r.versions.includes(version)) &&
    (!usage || r.usage===usage) &&
    (!query || [r.id,r.name,r.source,r.params].join(' ').toLowerCase().includes(query)))
}
