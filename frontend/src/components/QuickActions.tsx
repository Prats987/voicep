import { motion } from 'motion/react';
import { ArrowLeft, QrCode, Users, Zap, CreditCard, Landmark, Receipt, Smartphone, Plus } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

const actions = [
  { icon: QrCode, label: 'Scan QR', color: 'text-primary', bg: 'bg-primary/10' },
  { icon: Users, label: 'Split Bill', color: 'text-secondary', bg: 'bg-secondary/10' },
  { icon: Smartphone, label: 'Recharge', color: 'text-tertiary', bg: 'bg-tertiary/10' },
  { icon: Receipt, label: 'Utility Bills', color: 'text-primary', bg: 'bg-primary/10' },
  { icon: Landmark, label: 'Bank Transfer', color: 'text-secondary', bg: 'bg-secondary/10' },
  { icon: CreditCard, label: 'Credit Card', color: 'text-tertiary', bg: 'bg-tertiary/10' },
  { icon: Zap, label: 'Fastag', color: 'text-primary', bg: 'bg-primary/10' },
  { icon: Plus, label: 'Add Money', color: 'text-on-surface-variant', bg: 'bg-surface-highest' },
];

export default function QuickActions() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate('/home')}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Quick Actions</h1>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="grid grid-cols-3 gap-6"
        >
          {actions.map((action, i) => (
            <motion.button
              key={i}
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: i * 0.05 }}
              className="flex flex-col items-center gap-3 group"
            >
              <div className={`w-20 h-20 rounded-3xl ${action.bg} flex items-center justify-center ${action.color} border border-white/5 shadow-xl group-hover:scale-110 transition-transform duration-300`}>
                <action.icon className="w-8 h-8" />
              </div>
              <span className="text-[11px] font-bold uppercase tracking-widest text-on-surface-variant group-hover:text-primary transition-colors">
                {action.label}
              </span>
            </motion.button>
          ))}
        </motion.div>

        <div className="mt-16 space-y-6">
          <h3 className="font-headline font-bold text-lg px-1">Upcoming Payments</h3>
          <div className="space-y-3">
            {[
              { name: 'Airtel Broadband', date: 'Due in 2 days', amount: '₹ 999.00', icon: Smartphone },
              { name: 'Tata Power', date: 'Due in 5 days', amount: '₹ 2,450.00', icon: Zap }
            ].map((bill, i) => (
              <div key={i} className="glass-panel p-5 rounded-3xl flex items-center justify-between border-white/5">
                <div className="flex items-center gap-4">
                  <div className="w-12 h-12 rounded-2xl bg-surface-highest flex items-center justify-center text-primary">
                    <bill.icon className="w-6 h-6" />
                  </div>
                  <div>
                    <p className="font-bold text-on-surface">{bill.name}</p>
                    <p className="text-xs text-on-surface-variant">{bill.date}</p>
                  </div>
                </div>
                <div className="text-right">
                  <p className="font-headline font-bold text-on-surface">{bill.amount}</p>
                  <button className="text-[10px] font-bold uppercase tracking-widest text-primary hover:underline">Pay Now</button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </main>

      {/* Background Glow */}
      <div className="fixed -bottom-20 -right-20 w-80 h-80 bg-primary/5 rounded-full blur-[100px] -z-10"></div>
    </div>
  );
}
