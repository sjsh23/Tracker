// Routes. Every page except /login needs a session (RequireAuth).

import { Navigate, Route, Routes } from 'react-router'

import { Shell } from './components/Shell'
import { RequireAuth } from './lib/auth'
import { Activity } from './screens/Activity'
import { EditTransaction } from './screens/EditTransaction'
import { Home } from './screens/Home'
import { Login } from './screens/Login'
import { Placeholder, ReviewPlaceholder } from './screens/Placeholder'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <RequireAuth>
            <Shell />
          </RequireAuth>
        }
      >
        <Route index element={<Home />} />
        <Route path="transactions" element={<Activity />} />
        <Route path="transactions/:id" element={<EditTransaction />} />
        <Route path="add" element={<Placeholder title="Add" text="Adding transactions by hand comes next." />} />
        <Route path="review" element={<ReviewPlaceholder />} />
        <Route
          path="insights"
          element={<Placeholder title="Insights" text="Planned for after v1." />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
