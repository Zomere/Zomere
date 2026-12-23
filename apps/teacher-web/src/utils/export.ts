import type { ReportData } from '@/types'
// 【J6】Explicit string values prevent Excel from interpreting user content as formulas.
export async function downloadWorkbook(report:ReportData) {
  const { Workbook } = await import('exceljs')
  const book=new Workbook();book.creator='栖光镇教师端（Mock）'
  const sheet=book.addWorksheet('教学报表')
  sheet.addRow(report.columns);report.rows.forEach(row=>sheet.addRow(row.map(value=>typeof value==='number'?value:String(value))))
  sheet.getRow(1).font={bold:true,color:{argb:'FFFFFFFF'}};sheet.getRow(1).fill={type:'pattern',pattern:'solid',fgColor:{argb:'FF2563EB'}};sheet.getRow(1).height=26
  sheet.columns.forEach(column=>{column.width=23});sheet.views=[{state:'frozen',ySplit:1}]
  sheet.autoFilter={from:{row:1,column:1},to:{row:Math.max(1,report.rows.length+1),column:report.columns.length}}
  const note=book.addWorksheet('口径与范围');note.addRows([['报表',report.title],['范围',report.scope],['生成时间',report.generatedAt],['说明',report.note]]);note.columns=[{width:15},{width:95}]
  const buffer=await book.xlsx.writeBuffer()
  const url=URL.createObjectURL(new Blob([buffer],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}))
  const a=document.createElement('a');a.href=url;a.download=`${report.title}-演示.xlsx`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
}
// Print DOM is built using textContent, never raw HTML from student fields.
export function printReport(report:ReportData,win:Window) {
  const doc=win.document;doc.title=report.title;doc.body.replaceChildren()
  const style=doc.createElement('style');style.textContent='body{font:12px "Microsoft YaHei",sans-serif;padding:30px;color:#263b58}h1{font-size:22px}p{color:#718099}table{border-collapse:collapse;width:100%;font-size:10px}th,td{border:1px solid #d9e1ec;padding:9px;text-align:left;word-break:break-word}th{background:#edf3fe}thead{display:table-header-group}tr{break-inside:avoid}@page{size:A4 landscape;margin:12mm}';doc.head.append(style)
  const title=doc.createElement('h1');title.textContent=report.title;doc.body.append(title)
  const note=doc.createElement('p');note.textContent=`${report.scope} | ${report.note}`;doc.body.append(note)
  const table=doc.createElement('table'),thead=doc.createElement('thead'),tr=doc.createElement('tr')
  for(const column of report.columns){const th=doc.createElement('th');th.textContent=column;tr.append(th)}thead.append(tr);table.append(thead)
  const tbody=doc.createElement('tbody');for(const row of report.rows){const tr=doc.createElement('tr');for(const value of row){const td=doc.createElement('td');td.textContent=String(value);tr.append(td)}tbody.append(tr)}table.append(tbody);doc.body.append(table)
  win.focus();win.print()
}
