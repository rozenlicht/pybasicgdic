function Button = questdlgjn(Question,Title,Btn1,Btn2,Default,Position) %#ok<INUSD>
% Scripted replacement: without a queued answer, take the first button.
bgdic_queue('log','questdlgjn',Question);
try
    Button = bgdic_queue('pop','questdlgjn');
catch
    Button = Btn1;
end
end
