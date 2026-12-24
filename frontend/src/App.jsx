import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Alerts from "./pages/Alerts";
import BatteryHealth from "./pages/BatteryHealth";
import Maintenance from "./pages/Maintenance";
import Overview from "./pages/Overview";
import Vehicles from "./pages/Vehicles";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="vehicles" element={<Vehicles />} />
          <Route path="battery" element={<BatteryHealth />} />
          <Route path="maintenance" element={<Maintenance />} />
          <Route path="alerts" element={<Alerts />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
