// Copyright 2026 TAK-Solutions LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// W551 (#10): fill in the device's Remote Assist status after the page loads.
// Text only (textContent), never markup: the text comes from the server.
(function () {
  "use strict";
  var line = document.querySelector("[data-remote-assist-status]");
  if (!line) return;
  var pills = { online: "good", offline: "warn", not_enrolled: "warn", off: "", error: "bad" };
  fetch(line.getAttribute("data-url"), { credentials: "same-origin", headers: { Accept: "application/json" } })
    .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
    .then(function (body) {
      line.textContent = "";
      var pill = document.createElement("span");
      pill.className = "pill " + (pills[body.state] || "");
      pill.textContent = body.text || body.state;
      line.appendChild(pill);
      if (body.session_active) {
        line.appendChild(document.createTextNode(" A session is open now."));
      }
      line.classList.remove("muted");
      line.setAttribute("data-state", body.state);
    })
    .catch(function () { line.textContent = "Remote Assist status unavailable."; });
})();
