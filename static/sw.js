/* ResolveRadar service worker © 2026 Faris Ali Javed */
self.addEventListener('push',e=>{const d=e.data?e.data.json():{title:'ResolveRadar',body:'Ticket update'};
 e.waitUntil(self.registration.showNotification(d.title,{body:d.body}))});
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(clients.openWindow('/'))});
