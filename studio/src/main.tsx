import ReactDOM from 'react-dom/client'
import '@fontsource-variable/inter'
import '@fontsource-variable/jetbrains-mono'
import './style.css'
import App from './App'

const controls = import('./operators/manual')
void controls.then(({ default: Controls }) => {
  ReactDOM.createRoot(document.getElementById('root')!).render(<App Controls={Controls} />)
})
