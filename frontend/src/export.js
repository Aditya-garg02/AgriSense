export async function saveResultPdf(node, district) {
  const [{ toCanvas }, { jsPDF }] = await Promise.all([import('html-to-image'), import('jspdf')])
  const limit = performance.now() + 15000
  while (node.querySelector('.insight-skeleton') && performance.now() < limit) {
    await new Promise((resolve) => setTimeout(resolve, 140))
  }
  if (node.querySelector('.insight-skeleton')) throw new Error('District report is still loading')
  const details = [...node.querySelectorAll('details.pdf-detail')].map((element) => [element, element.open])
  node.classList.add('exporting-report')
  details.forEach(([element]) => { element.open = true })
  try {
    await Promise.all([document.fonts.ready, new Promise((resolve) => setTimeout(resolve, 460))])
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    if (!node.isConnected) throw new Error('District report was closed')
    const width = node.getBoundingClientRect().width
    const top = node.getBoundingClientRect().top
    const pageBreaks = [...node.querySelectorAll('[data-pdf-break]')]
      .map((element) => Math.round(element.getBoundingClientRect().top - top))
      .sort((a, b) => a - b)
    const canvas = await toCanvas(node, {
      backgroundColor: getComputedStyle(document.documentElement).getPropertyValue('--page').trim(),
      pixelRatio: Math.min(2, 7600 / Math.max(node.scrollHeight, width)),
      filter: (element) => !element.hasAttribute?.('data-export-ignore'),
      style: { margin: '0' },
    })
    const pdf = new jsPDF({ format: 'a4', unit: 'mm', compress: true })
    const margin = 9
    const pageWidth = pdf.internal.pageSize.getWidth()
    const innerWidth = pageWidth - margin * 2
    const pdfHeight = pdf.internal.pageSize.getHeight() - margin * 2
    const fitWidth = canvas.width * pdfHeight / canvas.height
    const pdfWidth = fitWidth >= innerWidth * 0.9 ? Math.min(innerWidth, fitWidth - 0.05) : innerWidth
    const left = (pageWidth - pdfWidth) / 2
    const maxHeight = Math.floor(canvas.width * pdfHeight / pdfWidth)
    const breaks = pageBreaks.map((position) => Math.round(position * canvas.width / width))
    let offset = 0
    while (offset < canvas.height) {
      const end = Math.min(canvas.height, offset + maxHeight)
      const boundary = end < canvas.height
        ? breaks.filter((position) => position <= end && position > offset + maxHeight * 0.55).at(-1)
        : undefined
      const height = (boundary ?? end) - offset
      const page = document.createElement('canvas')
      page.width = canvas.width
      page.height = height
      page.getContext('2d').drawImage(canvas, 0, offset, canvas.width, height, 0, 0, canvas.width, height)
      if (offset) pdf.addPage()
      pdf.addImage(page, 'PNG', left, margin, pdfWidth, height * pdfWidth / canvas.width, undefined, 'FAST')
      offset += height
    }
    pdf.setProperties({ title: `AgriSense • ${district}` })
    pdf.save(`AgriSense-${district.replace(/[^\p{L}\p{N}-]+/gu, '-')}.pdf`)
  } finally {
    details.forEach(([element, wasOpen]) => { element.open = wasOpen })
    node.classList.remove('exporting-report')
  }
}
