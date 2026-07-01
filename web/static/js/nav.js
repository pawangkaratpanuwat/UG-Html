const NAV_ITEMS = [
  { id: 'overview',    label: 'Overview',                      href: '/pages/index.html',        icon: '📊' },
  { id: 'inspection',  label: 'Inspection Sheet',              href: '/pages/inspection.html',   icon: '⚡' },
  { id: 'edit',        label: 'Edit Data',                     href: '/pages/edit.html',         icon: '✏️' },
  { id: 'map',         label: 'Manhole GPS Mapping',           href: '/pages/map.html',          icon: '🗺️' },
  { id: 'topology',    label: 'Network Topology',              href: '/pages/topology.html',     icon: '🔗' },
  { id: 'health',      label: 'Health Index & Risk',           href: '/pages/health-index.html', icon: '📋' },
  { id: '3d',          label: '3D Route (Sandbox)',            href: '/pages/3d-route.html',     icon: '🗽' },
];

const nav = {
  init(activeId) {
    document.getElementById('sidebar').innerHTML = `
      <div class="sidebar-header">
        <div class="sidebar-logo">GPSC</div>
        <div class="sidebar-title">Underground Cable System</div>
        <div class="sidebar-subtitle">Select Page:</div>
      </div>
      <nav class="sidebar-nav">
        ${NAV_ITEMS.map(it => `
          <a href="${it.href}" class="nav-item${it.id === activeId ? ' active' : ''}">
            <span class="nav-icon">${it.icon}</span>
            <span class="nav-label">${it.label}</span>
          </a>`).join('')}
      </nav>`;
  }
};
window.nav = nav;
