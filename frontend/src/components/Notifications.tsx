import { motion } from 'motion/react';
import { ArrowLeft, Bell, Shield, Wallet, Zap, MessageSquare } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

const notifications = [
  {
    id: 1,
    type: 'payment',
    title: 'Payment Received',
    message: '₹ 5,000.00 received from Sarah Miller via VoicePay.',
    time: '2 mins ago',
    icon: Wallet,
    color: 'text-primary',
    bg: 'bg-primary/10'
  },
  {
    id: 2,
    type: 'security',
    title: 'New Device Login',
    message: 'Your account was accessed from a new device: iPhone 15 Pro.',
    time: '1 hour ago',
    icon: Shield,
    color: 'text-secondary',
    bg: 'bg-secondary/10'
  },
  {
    id: 3,
    type: 'system',
    title: 'System Update',
    message: 'VoicePay v2.4.0 is now live with improved vocal hashing.',
    time: '5 hours ago',
    icon: Zap,
    color: 'text-tertiary',
    bg: 'bg-tertiary/10'
  },
  {
    id: 4,
    type: 'message',
    title: 'New Message',
    message: 'David Chen sent you a payment request for "Dinner Split".',
    time: 'Yesterday',
    icon: MessageSquare,
    color: 'text-primary',
    bg: 'bg-primary/10'
  }
];

export default function Notifications() {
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
        <h1 className="text-xl font-bold tracking-tighter text-on-surface font-headline">Notifications</h1>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="space-y-4"
        >
          <div className="flex justify-between items-center px-1 mb-6">
            <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Recent Alerts</span>
            <button className="text-xs font-bold uppercase tracking-widest text-primary hover:underline">Mark all as read</button>
          </div>

          {notifications.map((notif, i) => (
            <motion.div
              key={notif.id}
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
              className="glass-panel p-5 rounded-3xl flex gap-4 border-white/5 hover:bg-surface-high transition-colors cursor-pointer group"
            >
              <div className={`w-12 h-12 rounded-2xl ${notif.bg} flex items-center justify-center ${notif.color} shrink-0 group-hover:scale-110 transition-transform`}>
                <notif.icon className="w-6 h-6" />
              </div>
              <div className="flex-1 space-y-1">
                <div className="flex justify-between items-start">
                  <h4 className="font-bold text-on-surface">{notif.title}</h4>
                  <span className="text-[10px] text-on-surface-variant font-medium">{notif.time}</span>
                </div>
                <p className="text-sm text-on-surface-variant leading-relaxed">
                  {notif.message}
                </p>
              </div>
            </motion.div>
          ))}
        </motion.div>

        <div className="mt-12 text-center">
          <p className="text-xs text-on-surface-variant/50 font-medium">Showing notifications from the last 30 days</p>
        </div>
      </main>

      {/* Background Glow */}
      <div className="fixed top-[-10%] left-[-10%] w-96 h-96 bg-secondary/5 blur-[120px] rounded-full -z-10"></div>
    </div>
  );
}
