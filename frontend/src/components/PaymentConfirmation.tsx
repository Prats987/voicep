import { motion } from 'motion/react';
import { ArrowLeft, ChevronRight, ShieldCheck, Wallet } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { getFlowState } from '../lib/flowStore';

export default function PaymentConfirmation() {
  const navigate = useNavigate();
  const flow = getFlowState();
  const amount = flow.paymentSession?.intent.amount || 1200;
  const recipient = flow.paymentSession?.intent.recipient || 'Sarah Miller';

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate('/home')}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Review Payment</h1>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-8"
        >
          {/* Amount Display */}
          <div className="text-center space-y-2 py-8">
            <span className="text-xs font-bold uppercase tracking-[0.2em] text-on-surface-variant">Sending to {recipient}</span>
            <h2 className="text-5xl font-headline font-bold tracking-tight">₹ {amount.toFixed(2)}</h2>
            <div className="inline-flex items-center gap-2 px-3 py-1 bg-surface-highest rounded-full border border-white/5">
              <div className="w-2 h-2 rounded-full bg-primary"></div>
              <span className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">Vocal Signature Verified</span>
            </div>
          </div>

          {/* Details Card */}
          <div className="glass-panel rounded-[32px] p-6 border-white/5 space-y-6">
            <div className="flex justify-between items-center">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-2xl bg-primary/10 flex items-center justify-center text-primary">
                  <Wallet className="w-6 h-6" />
                </div>
                <div>
                  <p className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">From Wallet</p>
                  <p className="font-bold text-on-surface">Main Account (...4920)</p>
                </div>
              </div>
              <button className="text-primary">
                <ChevronRight className="w-5 h-5" />
              </button>
            </div>

            <div className="h-[1px] bg-white/5 w-full"></div>

            <div className="space-y-4">
              <div className="flex justify-between items-center">
                <span className="text-sm text-on-surface-variant">Transaction Fee</span>
                <span className="text-sm font-bold text-on-surface">₹ 0.00</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-sm text-on-surface-variant">Network</span>
                <span className="text-sm font-bold text-secondary">VoicePay Chain</span>
              </div>
              <div className="flex justify-between items-center pt-2">
                <span className="text-lg font-headline font-bold text-on-surface">Total Amount</span>
                <span className="text-lg font-headline font-bold text-primary">₹ {amount.toFixed(2)}</span>
              </div>
            </div>
          </div>

          {/* Security Note */}
          <div className="flex items-start gap-3 px-2">
            <ShieldCheck className="w-5 h-5 text-primary shrink-0" />
            <p className="text-xs text-on-surface-variant leading-relaxed">
              This transaction will be authorized using your unique vocal biometric signature and recorded on an immutable blockchain ledger.
            </p>
          </div>

          <div className="pt-8">
            <button 
              onClick={() => navigate('/payment-processing')}
              className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all flex items-center justify-center gap-3"
            >
              Confirm with Voice
              <ChevronRight className="w-5 h-5" />
            </button>
          </div>
        </motion.div>
      </main>

      {/* Background Glow */}
      <div className="fixed -top-20 -left-20 w-80 h-80 bg-primary/5 rounded-full blur-[100px] -z-10"></div>
    </div>
  );
}
