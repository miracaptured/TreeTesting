import type * as ApexCharts from 'apexcharts';
import * as Plotly from 'plotly.js-dist-min';
import { CardSortTaskInfo } from 'src/app/models/task-info';
import { TaskType } from 'src/app/models/task-type';
import { AnalyticsReportExtended } from 'src/app/models/analytics-report';
import { TranslocoService } from '@ngneat/transloco';

const colors = ['#3EA942', '#D3C0D4', '#E76A6C', '#9c3f2f', '#5c8c46', '#7c468c'];

// Capture static charts before html2canvas clones the DOM. Keep live charts untouched.
async function matrix(host: HTMLElement, task: CardSortTaskInfo, matches: boolean, title: string) {
  const rows = matches ? task.values : task.categories;
  const counts = matches ? task.matchTableData : task.distribution;
  // ng-apexcharts registers the same constructor used by the screen charts.
  const Chart = (window as unknown as Window & {ApexCharts: typeof ApexCharts}).ApexCharts;
  const chart = new Chart(host, {
    chart: {
      type: 'heatmap', width: Math.max(1200, task.values.length * 38 + 220),
      height: Math.max(350, rows.length * 28 + 260),
      toolbar: {show: false}, animations: {enabled: false}
    },
    series: rows.map((name, i) => ({
      name, data: task.values.map((x, j) => ({x, y: counts[i][j]}))
    })),
    colors: matches ? colors.slice(0, 1) : [...colors],
    title: {text: title},
    xaxis: {labels: {rotate: -65, rotateAlways: task.values.length > 12, maxHeight: 205}},
    yaxis: {labels: {maxWidth: 210}},
    dataLabels: {enabled: true, style: {colors: ['#202020']}}
  });
  try {
    await chart.render();
    const result = await chart.dataURI({scale: 2});
    if ('imgURI' in result) return result.imgURI;
    throw new Error('Missing PDF chart');
  } finally {
    chart.destroy();
  }
}

async function branches(host: HTMLElement, graph: any, count: number) {
  const {data, layout} = graph;
  // Keep the original scale and percentages, skip ticks too close to print.
  const axis = layout.xaxis;
  const ticks = Array.from(new Set<number>(axis.tickvals)).sort((a, b) => a - b);
  const gap = (axis.range[1] - axis.range[0]) / 20;
  const visible: number[] = [];
  for (const tick of ticks) {
    if (!visible.length || tick - visible[visible.length - 1] >= gap) visible.push(tick);
  }
  const last = ticks[ticks.length - 1];
  if (visible.length > 1 && last > visible[visible.length - 1]) visible[visible.length - 1] = last;
  const size = {width: 1400, height: Math.max(400, count * 26 + 140)};
  try {
    await Plotly.newPlot(host, structuredClone(data), {
      ...structuredClone(layout), ...size, autosize: false, margin: {l: 230, r: 60, t: 40, b: 70},
      xaxis: {...axis, type: 'linear', tickmode: 'array', tickvals: visible,
        ticktext: visible.map(tick => axis.ticktext[axis.tickvals.indexOf(tick)])}
    }, {staticPlot: true});
    return await Plotly.toImage(host, {...size, format: 'png', scale: 2});
  } finally {
    Plotly.purge(host);
  }
}

export async function prepareCharts(report: HTMLElement, model: AnalyticsReportExtended, t: TranslocoService) {
  const tasks = (model.tasksInfo ?? []).filter(task => task.taskType === TaskType.CardSort) as CardSortTaskInfo[];
  const blocks = report.querySelectorAll('app-cardsort-task-info');
  const images: string[] = [];
  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;left:-10000px;top:0;width:1600px;background:white';
  document.body.append(host);
  try {
    for (const [i, task] of tasks.entries()) {
      if (!task.distribution.some(row => row.some(n => n > 0))) continue;
      images.push(await matrix(host, task, false, t.translate('analytics.heatmapLabel')));
      images.push(await matrix(host, task, true, t.translate('analytics.matchTableLabel')));
      if (task.dendrogramData.icoord.length) {
        const graph = blocks[i].querySelector('.js-plotly-plot');
        images.push(await branches(host, graph, task.values.length));
      }
    }
  } finally {
    host.remove();
  }

  return async (_doc: Document, clone: HTMLElement) => {
    // html2canvas replaces Angular element names, so target native wrappers.
    const copies = clone.querySelectorAll('[data-pdf-chart]');
    if (copies.length !== images.length) throw new Error('Incomplete chart set');
    for (const [i, src] of images.entries()) {
      const image = _doc.createElement('img');
      image.style.cssText = 'display:block;width:100%;height:auto';
      image.src = src;
      // html2canvas freezes the screen heights on custom elements and their
      // descendants. Let the PDF grow with the expanded rows all the way up.
      for (let parent = copies[i].parentElement; parent; parent = parent.parentElement) {
        parent.style.setProperty('height', 'auto', 'important');
        parent.style.setProperty('max-height', 'none', 'important');
        parent.style.setProperty('overflow', 'visible', 'important');
        if (parent === clone) break;
      }
      copies[i].replaceWith(image);
      await image.decode();
    }
  };
}

