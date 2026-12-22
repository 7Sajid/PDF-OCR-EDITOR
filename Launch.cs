using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("Folio PDF Editor")]
[assembly: AssemblyVersion("1.0.0.0")]
class Folio {
    [STAThread] static int Main(string[] args) {
        try {
            string home=AppDomain.CurrentDomain.BaseDirectory;
            string python=Path.Combine(home,@".venv\Scripts\pythonw.exe");
            if(!File.Exists(python)) throw new Exception("Keep the .venv folder next to PDF Editor.exe.");
            string arg="";
            bool test=args.Length>0 && args[0]=="--self-test";
            if(test) arg=" --self-test";
            else if(args.Length>0) arg=" \""+Path.GetFullPath(args[0])+"\"";
            ProcessStartInfo info=new ProcessStartInfo(python,"-E -s -B editor.py"+arg);
            info.WorkingDirectory=home; info.UseShellExecute=false; info.CreateNoWindow=true;
            using(Process p=Process.Start(info)) {
                p.WaitForExit();
                if(p.ExitCode!=0 && !test) MessageBox.Show("Folio stopped. Check Folio.log in the editor folder.","Folio PDF Editor");
                return p.ExitCode;
            }
        } catch(Exception ex) {MessageBox.Show(ex.Message,"Folio PDF Editor");return 1;}
    }
}
