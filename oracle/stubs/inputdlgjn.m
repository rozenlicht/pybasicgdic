function Answer = inputdlgjn(Prompt, Title, NumLines, DefAns, Position) %#ok<INUSD>
% Scripted replacement: an empty queued answer means "use the defaults".
a = bgdic_queue('pop','inputdlgjn');
if ischar(a) && strcmp(a,'cancel')
    Answer = {};
elseif isempty(a)
    Answer = DefAns(:);
else
    Answer = a(:);
end
end
