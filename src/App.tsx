import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import CallSessions from './pages/CallSessions'
import './App.css'

function App() {
  return (
    <Router>
      <div className="app">
        <Routes>
          <Route path="/" element={<CallSessions />} />
          <Route path="/handle-calls" element={<CallSessions />} />
        </Routes>
      </div>
    </Router>
  )
}

export default App

