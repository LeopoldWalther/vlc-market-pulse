/**
 * pipelineAwsCostChartRenderer — stacked monthly bar chart of AWS cost per
 * service (FEATURE-013, task 13.10).
 *
 * Design pattern: Strategy + Factory (mirrors the other pipeline_*_chart.js
 * renderers).
 *
 * Consumes: pipeline_health.buildAwsCostSeries(document), which reduces
 * aws_cost.details.monthly_cost_by_service (schema v1.1/v1.2) to a null-safe
 * {months, services, valuesByService, coverageByMonth, trackedSince} shape.
 *
 * FEATURE-021: months before the cost tag existed are 'untracked'. They are
 * shaded and carry no bars; one language-neutral note shows the tracking
 * start date (renderers get no locale; the localized explanation lives in the
 * threshold caption).
 */

import { buildLayout } from '../chart_theme.js';
import { buildAwsCostSeries } from '../pipeline_health.js';

/**
 * @param {{months: string[], services: string[], valuesByService: Record<string, number[]>}} series
 * @returns {Array<object>} One stacked Plotly bar trace per service.
 */
function toTraces(series) {
  return series.services.map((service) => ({
    name: service,
    x: series.months,
    y: series.valuesByService[service],
    type: 'bar',
    meta: { service },
  }));
}

/**
 * Index range of the leading untracked months, or null when there are none.
 *
 * @param {string[]} coverageByMonth
 * @returns {{first: number, last: number}|null}
 */
function untrackedRange(coverageByMonth) {
  const indexes = coverageByMonth
    .map((coverage, index) => (coverage === 'untracked' ? index : -1))
    .filter((index) => index >= 0);
  if (indexes.length === 0) {
    return null;
  }
  return { first: indexes[0], last: indexes[indexes.length - 1] };
}

/**
 * Shading + tracking-start note for untracked/partial months.
 *
 * @param {{coverageByMonth: string[], trackedSince: string|null}} series
 * @returns {{shapes: Array<object>, annotations: Array<object>}}
 */
function coverageDecorations(series) {
  const range = untrackedRange(series.coverageByMonth);
  const hasGap = range !== null || series.coverageByMonth.includes('partial');
  if (!hasGap || !series.trackedSince) {
    return { shapes: [], annotations: [] };
  }
  // Categorical x-axis: category i sits at position i, so ±0.5 covers whole bars.
  const shapes = range
    ? [
        {
          type: 'rect',
          xref: 'x',
          yref: 'paper',
          x0: range.first - 0.5,
          x1: range.last + 0.5,
          y0: 0,
          y1: 1,
          fillcolor: 'rgba(128, 128, 128, 0.15)',
          line: { width: 0 },
          layer: 'below',
        },
      ]
    : [];
  const annotations = [
    {
      xref: 'paper',
      yref: 'paper',
      x: 0,
      y: 1,
      xanchor: 'left',
      yanchor: 'bottom',
      showarrow: false,
      text: `Project=vlc-pulse ≥ ${series.trackedSince}`,
    },
  ];
  return { shapes, annotations };
}

export const pipelineAwsCostChartRenderer = {
  id: 'pipeline-aws-cost-chart',
  title: 'AWS cost history',

  /**
   * @param {object|null|undefined} document - Full pipeline-health JSON document.
   * @param {{viewport?: string, colorScheme?: string}} [context]
   * @returns {{data: Array<object>, layout: object}}
   */
  render(document, context = { viewport: 'desktop', colorScheme: 'light' }) {
    const layout = buildLayout({
      viewport: context.viewport,
      colorScheme: context.colorScheme,
      overrides: {
        barmode: 'stack',
        yaxis: { title: { text: 'Cost (USD)' } },
      },
    });

    const series = buildAwsCostSeries(document);
    if (series.months.length === 0) {
      return { data: [], layout: { ...layout, title: { text: this.title } } };
    }

    const decorated = { ...layout, title: { text: this.title }, ...coverageDecorations(series) };
    if (series.services.length === 0) {
      // Review M3: every month untracked - keep the month axis and the note
      // visible through one invisible, legend-less trace.
      const placeholder = {
        name: '',
        x: series.months,
        y: series.months.map(() => null),
        type: 'bar',
        showlegend: false,
        hoverinfo: 'skip',
      };
      return { data: [placeholder], layout: decorated };
    }

    return { data: toTraces(series), layout: decorated };
  },
};
