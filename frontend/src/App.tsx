import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Splash from './components/Splash';
import Onboarding from './components/Onboarding';
import SignUp from './components/SignUp';
import Login from './components/Login';
import Home from './components/Home';
import Settings from './components/Settings';
import Consent from './components/Consent';
import LanguageSelection from './components/LanguageSelection';
import VoiceEnrollment from './components/VoiceEnrollment';
import QuickActions from './components/QuickActions';
import Notifications from './components/Notifications';
import Contacts from './components/Contacts';
import VoiceCapture from './components/VoiceCapture';
import VerificationProgress from './components/VerificationProgress';
import SecurityChallenge from './components/SecurityChallenge';
import PaymentConfirmation from './components/PaymentConfirmation';
import PaymentCommand from './components/PaymentCommand';
import PaymentProcessing from './components/PaymentProcessing';
import PaymentSuccess from './components/PaymentSuccess';
import PaymentFailed from './components/PaymentFailed';
import TransactionHistory from './components/TransactionHistory';
import BlockchainExplorer from './components/BlockchainExplorer';
import DeleteConfirmation from './components/DeleteConfirmation';

export default function App() {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<Splash />} />
        <Route path="/onboarding" element={<Onboarding />} />
        <Route path="/signup" element={<SignUp />} />
        <Route path="/login" element={<Login />} />
        <Route path="/consent" element={<Consent />} />
        <Route path="/languages" element={<LanguageSelection />} />
        <Route path="/voice-enrollment" element={<VoiceEnrollment />} />
        <Route path="/home" element={<Home />} />
        <Route path="/quick-actions" element={<QuickActions />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/contacts" element={<Contacts />} />
        <Route path="/voice-capture" element={<VoiceCapture />} />
        <Route path="/verification-progress" element={<VerificationProgress />} />
        <Route path="/security-challenge" element={<SecurityChallenge />} />
        <Route path="/payment-confirmation" element={<PaymentConfirmation />} />
        <Route path="/payment-command" element={<PaymentCommand />} />
        <Route path="/payment-processing" element={<PaymentProcessing />} />
        <Route path="/payment-success" element={<PaymentSuccess />} />
        <Route path="/payment-failed" element={<PaymentFailed />} />
        <Route path="/transaction-history" element={<TransactionHistory />} />
        <Route path="/blockchain-explorer" element={<BlockchainExplorer />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/delete-confirmation" element={<DeleteConfirmation />} />
      </Routes>
    </Router>
  );
}
