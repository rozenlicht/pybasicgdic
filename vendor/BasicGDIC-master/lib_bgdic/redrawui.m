function redrawui(allowCallbacks)
%REDRAWUI Refresh the BasicGDIC figure.
%   redrawui() paints pending changes and does not run control callbacks.
%   On R2025 and later, a full drawnow inside a button callback runs that
%   same callback again, which locks the window and pegs the CPU.
%   redrawui(true) still accepts callbacks, and is only for the correlation
%   loop so Stop and Continue can be seen.

if nargin < 1 || ~allowCallbacks
    drawnow nocallbacks
else
    drawnow limitrate
end
end
