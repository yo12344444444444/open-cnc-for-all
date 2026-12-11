// PM2 config — used on the Windows PC fallback (and works on any Linux box too).
//   npm run build && pm2 start ecosystem.config.cjs && pm2 save
module.exports = {
  apps: [
    {
      name: 'whatsapp-bot',
      script: 'dist/index.js',
      cwd: __dirname,
      node_args: '--enable-source-maps',
      instances: 1, // NEVER more than one: two copies = WhatsApp "session replaced"
      autorestart: true,
      exp_backoff_restart_delay: 2000,
      max_memory_restart: '400M',
      kill_timeout: 12000, // give graceful shutdown time to close the socket
      time: true,
      env: { NODE_ENV: 'production' },
    },
  ],
};
