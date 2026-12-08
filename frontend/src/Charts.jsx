import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { History } from 'lucide-react'
import { ChartData } from './InsightCharts'

const tooltipStyle = { background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12 }

export function TrendChart({ prediction, i18n }) {
  const { t, number } = i18n
  const data = prediction.trend
  return (
    <section className="surface chart-card" data-pdf-break>
      <header className="section-heading">
        <span className="tile-icon"><History size={20} aria-hidden="true" /></span>
        <div><h3>{t('history')}</h3><p>{t('historyContext')}</p></div>
      </header>
      {!data.length ? <p className="muted">{t('noDistrictHistory')}</p> : (
        <div className="chart" role="img" aria-label={t('history')}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 12, right: 18, left: 0, bottom: 4 }}>
              <defs><linearGradient id="trend-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="var(--rain)" stopOpacity={0.38} />
                <stop offset="100%" stopColor="var(--rain)" stopOpacity={0.03} />
              </linearGradient></defs>
              <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 5" />
              <XAxis dataKey="year" type="number" domain={['dataMin', 'dataMax']} allowDecimals={false} minTickGap={14}
                tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <YAxis width={36} tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <Tooltip contentStyle={tooltipStyle} formatter={(value) => [`${number(value, 2)} t/ha`, t('observedYield')]}/>
              <Area type="linear" dataKey="yield_t_ha" stroke="var(--chart-line)" strokeWidth={2.7}
                fill="url(#trend-fill)" dot={{ r: 3, strokeWidth: 1 }} isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
      {data.length > 0 && <ChartData caption={t('history')} columns={[t('reportingYear'), t('observedYield')]}
        rows={data.map((row) => [row.year, `${number(row.yield_t_ha, 2)} t/ha`])} i18n={i18n} />}
    </section>
  )
}
