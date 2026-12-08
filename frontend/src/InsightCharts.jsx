import {
  CartesianGrid, Cell, Bar, ComposedChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { useReducedMotion } from 'framer-motion'

const tooltipStyle = { background: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 10 }

export function ChartData({ caption, columns, rows, i18n }) {
  return (
    <details className="chart-data" data-export-ignore>
      <summary>{i18n.t('viewData')}</summary>
      <div className="table-scroll"><table>
        <caption>{caption}</caption>
        <thead><tr>{columns.map((label, index) => <th key={index} scope="col">{label}</th>)}</tr></thead>
        <tbody>{rows.map((row, index) => <tr key={index}>{row.map((value, column) => column === 0
          ? <th key={column} scope="row">{value ?? '—'}</th>
          : <td key={column}>{value ?? '—'}</td>)}</tr>)}</tbody>
      </table></div>
    </details>
  )
}

export function WeatherNormals({ data, i18n }) {
  const { t, number, month } = i18n
  const reduced = useReducedMotion()
  const rows = data.monthly.map((entry) => ({ ...entry, label: month(entry.month) }))
  const rain = `${t('monthlyRain')} (mm)`
  const heat = `${t('temperature')} (°C)`
  const humidity = `${t('humidity')} (%)`
  return (
    <>
      <div className="chart-legend">
        <span><i className="rain-color" />{rain}</span><span><i className="temp-color" />{heat}</span>
        <span><i className="humidity-color" />{humidity}</span>
      </div>
      <div className="chart insight-chart" role="img" aria-label={t('climate')}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, left: 0, right: 5, bottom: 4 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={8} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
            <YAxis yAxisId="mm" width={32} tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
            <YAxis yAxisId="c" orientation="right" width={29} tickLine={false} axisLine={false}
              tick={{ fill: 'var(--temperature)', fontSize: 11 }} />
            <YAxis yAxisId="pct" hide domain={[0, 100]} />
            <Tooltip contentStyle={tooltipStyle} formatter={(value, label) => [number(value), label]} />
            <Bar yAxisId="mm" dataKey="rainfall" name={rain} fill="var(--rain)" radius={[4, 4, 0, 0]}
              maxBarSize={27} isAnimationActive={!reduced} animationDuration={420}>
              {rows.map((item) => <Cell key={item.month} opacity={data.season_months.includes(item.month) ? 1 : 0.28} />)}
            </Bar>
            <Line yAxisId="c" dataKey="temperature" name={heat} stroke="var(--temperature)" strokeWidth={2.4}
              dot={false} type="monotone" isAnimationActive={!reduced} animationDuration={420} />
            <Line yAxisId="pct" dataKey="humidity" name={humidity} stroke="var(--humidity-line)" strokeWidth={2.2}
              dot={false} strokeDasharray="5 4" type="monotone" isAnimationActive={!reduced} animationDuration={420} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <ChartData caption={t('climate')} columns={[t('month'), rain, heat, humidity]} i18n={i18n}
        rows={rows.map((row) => [row.label, ...[row.rainfall, row.temperature, row.humidity]
          .map((value) => value == null ? t('dataUnavailable') : number(value))])} />
    </>
  )
}

export function Sparkline({ data, field, label, i18n, format }) {
  const reduced = useReducedMotion()
  const values = data.map(({ date, month, ...item }) => ({ ...item, label: month ?? date }))
  const hasValues = values.some((row) => row[field] != null)
  if (!hasValues) return <p className="muted">{i18n.t('dataUnavailable')}</p>
  return (
    <>
      <div className="chart sparkline" role="img" aria-label={label}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={values} margin={{ top: 8, left: 2, right: 5, bottom: 1 }}>
            <XAxis dataKey="label" tickLine={false} axisLine={false}
              tick={{ fill: 'var(--muted)', fontSize: 10 }} minTickGap={24} />
            <YAxis hide domain={['auto', 'auto']} />
            <Tooltip contentStyle={tooltipStyle} formatter={(value) => [format(value), label]} />
            <Line dataKey={field} stroke="var(--chart-line)" strokeWidth={2.4} dot={{ r: 2.4 }}
              activeDot={{ r: 5 }} connectNulls={false} isAnimationActive={!reduced} animationDuration={360} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ChartData caption={label} columns={[i18n.t('date'), label]} i18n={i18n}
        rows={values.map((row) => [row.label, row[field] == null ? null : format(row[field])])} />
    </>
  )
}
