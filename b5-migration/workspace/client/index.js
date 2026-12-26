(function () {
  'use strict';
  var root = document.getElementById('root');
  var ReactDOM = window.ReactDOM;
  var LegacyMemberList = window.B5LegacyClient.LegacyMemberList;
  ReactDOM.createRoot(root).render(window.React.createElement(LegacyMemberList));
})();
