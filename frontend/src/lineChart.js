import {
  Chart, CategoryScale, LinearScale, LineController, LineElement, PointElement, Legend, Tooltip,
} from 'chart.js'

// Both dashboard plots are line charts with categorical date labels.
Chart.register(CategoryScale, LinearScale, LineController, LineElement, PointElement, Legend, Tooltip)

export default Chart
