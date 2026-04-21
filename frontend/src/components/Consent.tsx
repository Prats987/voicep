import { motion } from 'motion/react';
import { ArrowLeft, Shield, CheckCircle2, FileText } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { updateFlowState } from '../lib/flowStore';

export default function Consent() {
  const navigate = useNavigate();

  const points = [
    {
      title: "Biometric Voice Signature",
      description: "We convert your voice into a unique mathematical hash. Your actual audio is never stored on our servers."
    },
    {
      title: "DPDP Act Compliance",
      description: "Your data is processed according to the Digital Personal Data Protection Act. You have full right to erasure."
    },
    {
      title: "Blockchain Security",
      description: "Transactions are secured on a private immutable ledger, ensuring non-repudiation and transparency."
    }
  ];

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate('/signup')}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">Privacy & Consent</h1>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-8"
        >
          <div className="flex flex-col items-center text-center space-y-4">
            <div className="w-20 h-20 rounded-3xl bg-primary/10 flex items-center justify-center text-primary shadow-2xl shadow-primary/10">
              <Shield className="w-10 h-10" />
            </div>
            <h2 className="text-3xl font-headline font-bold tracking-tight">Your Data, Your Control</h2>
            <p className="text-on-surface-variant">Please review how we handle your vocal biometric data before proceeding.</p>
          </div>

          <div className="space-y-4">
            {points.map((point, i) => (
              <motion.div 
                key={i}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.1 }}
                className="glass-panel p-5 rounded-2xl flex gap-4 border-white/5"
              >
                <div className="mt-1">
                  <CheckCircle2 className="w-5 h-5 text-primary" />
                </div>
                <div className="space-y-1">
                  <h4 className="font-bold text-on-surface">{point.title}</h4>
                  <p className="text-sm text-on-surface-variant leading-relaxed">{point.description}</p>
                </div>
              </motion.div>
            ))}
          </div>

          <div className="bg-surface-highest/50 p-4 rounded-xl flex items-center gap-3 border border-white/5">
            <FileText className="text-primary w-5 h-5 shrink-0" />
            <p className="text-[11px] text-on-surface-variant font-medium leading-tight">
              By tapping "I Agree", you provide explicit consent to VoicePay to process your biometric data for payment authentication.
            </p>
          </div>

          <div className="pt-4 space-y-4">
            <button 
              onClick={() => {
                updateFlowState({ consentGiven: true });
                navigate('/languages');
              }}
              className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all"
            >
              I Agree & Continue
            </button>
            <button 
              onClick={() => navigate('/onboarding')}
              className="w-full text-sm text-on-surface-variant font-bold uppercase tracking-widest hover:text-primary transition-colors"
            >
              Decline
            </button>
          </div>
        </motion.div>
      </main>

      {/* Background Glow */}
      <div className="fixed -bottom-20 -left-20 w-80 h-80 bg-primary/10 rounded-full blur-[100px] -z-10"></div>
    </div>
  );
}
